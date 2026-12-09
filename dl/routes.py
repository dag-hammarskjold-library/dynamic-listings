import re
from werkzeug.security import check_password_hash, generate_password_hash
import json
from flask import Blueprint, jsonify, redirect, render_template, request, send_file, session, url_for
from pymongo.errors import OperationFailure
from pymongo.mongo_client import MongoClient
import datetime
from datetime import date
from .tools import add_log
from .refresh import refresh_scmo
from .refresh_ga import execute_refresh_ga
from .ga_listing_bulk import ga_date_pad_field_paths, ga_record_label, resolve_ga_bulk_fields
from .listing_bulk_core import bulk_update_records, fix_date_fields_on_records
from .sc_listing_bulk import resolve_sc_bulk_fields, sc_date_pad_field_paths, sc_record_label
from .veto_bulk_update import bulk_update_listing, resolve_bulk_update_fields
from .veto_date_pad import fix_veto_listing_dates, veto_date_field_name
from .veto_html_import import (
    VETO_DEFAULT_LISTING_ID,
    VETO_COLUMN_ORDER,
    compose_veto_cell_html,
    empty_veto_document as _empty_veto_document,
    import_veto_records_from_html_contents,
    import_veto_records_from_html_files,
    veto_legacy_html_field_unset,
    veto_per_lang_field_names as _veto_per_lang_field_names,
)
from bson.objectid import ObjectId
import requests
from dotenv import load_dotenv
from bson import json_util
import os
#from collections import defaultdict


# definition of the Blueprint
main=Blueprint("main",__name__)

# connection to the database
#config = dotenv_values(".env")
load_dotenv()


def _mongodb_client():
    """App DB client. Local dev uses UAT SSM URI when DLX_REST_LOCAL (see .env Atlas creds)."""
    uri = os.getenv("DATABASE_CONN") or os.getenv("MONGO_CS")
    if os.environ.get("DLX_REST_LOCAL"):
        try:
            import boto3

            uri = boto3.client("ssm", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1")).get_parameter(
                Name="uatISSU-admin-connect-string",
                WithDecryption=True,
            )["Parameter"]["Value"]
        except Exception as exc:
            print(f"Could not load Mongo URI from SSM for local dev: {exc}")
    if not uri:
        raise RuntimeError("DATABASE_CONN (or MONGO_CS) is not configured")
    return MongoClient(uri)


my_client = _mongodb_client()


####################################################################################################################
####################################################################################################################
############  LOGIN ROUTES
####################################################################################################################
####################################################################################################################

@main.route("/", methods=["GET","POST"])
@main.route("/login", methods=["GET","POST"])
def login():
    
    error=None
    
    # check the method called
    if request.method=="GET":
        if session.get("username"):
            return redirect(url_for("main.index"))
        return render_template("login.html")
     
    if request.method=="POST":
        
        # check if it's the special user
        if request.form.get("email") == os.getenv("DEFAULT_USER"):

            #if request.form.get("password")==config["DEFAULT_USER_PWD"]:
            if request.form.get("password") == os.getenv("DEFAULT_USER_PWD"):
                
                # special user
                #add_log(datetime.datetime.now(tz=datetime.timezone.utc),config["DEFAULT_USER_NAME"],"Connected to the system!!!")
                add_log(datetime.datetime.now(tz=datetime.timezone.utc),os.getenv("DEFAULT_USER_NAME"),"Connected to the system!!!")
                
                # add the username to the session
                #session['username'] = config["DEFAULT_USER_NAME"]
                session["username"] = os.getenv("DEFAULT_USER_NAME")
                session.modified = True
                return redirect(url_for("main.index"))

        
        # check if the user exists in the database with the good password
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_users_collection"]


        email = (request.form.get("email") or "").strip()
        user = {"email": email}

        try:
            results = list(my_collection.find(user))
        except OperationFailure:
            error = "User not found in the database!!!"
            return render_template("login.html", error=error)

        find_record=False

        if (len(results)==0):
            # user not found
            error="User not found in the database!!!"
            return render_template("login.html",error=error)
        else :
                    
            for result in results:
                if check_password_hash(result["password"],request.form.get("password")):
            
                    # user found
                    add_log(datetime.datetime.now(tz=datetime.timezone.utc),request.form.get("email"),"Connected to the system!!!")
                    
                    # add the username to the session
                    session["username"] = result.get("name") or ""
                    session.modified = True
                    find_record=True

                    if session["username"]:
                        return redirect(url_for("main.index"))
                    else:
                        return render_template("login.html",error="Invalid user data")
                    
            if find_record==False:
                error="Incorrect password."
                return render_template("login.html",error=error)

@main.route("/login_classic", methods=["GET", "POST"])
def login_classic():
    """Legacy URL — POST reuses modern login; GET redirects to modern sign-in."""
    if request.method == "POST":
        return login()
    return redirect(url_for("main.login"))

####################################################################################################################
####################################################################################################################
############  TEST ROUTE
####################################################################################################################
####################################################################################################################

@main.route("/test")
def test():
    if session['username']!="":
        #return render_template('index.html',version=config["ACTUAL_VERSION"],session_username=session['username'])
        return render_template('test.html',version=os.getenv("ACTUAL_VERSION"),session_username=session['username'])
    else:
        return redirect("login.html")
        

####################################################################################################################
####################################################################################################################
############  INDEX ROUTES
####################################################################################################################
####################################################################################################################

@main.route("/help")
def application_help():
    from_login = request.args.get("from") == "login"
    embedded = request.args.get("embedded") == "1"
    ctx = {"from_login": from_login, "embedded": embedded}
    if session.get("username"):
        return render_template(
            "help_page.html",
            session_username=session["username"],
            **ctx,
        )
    return render_template("help_login.html", **ctx)


@main.route("/index")
def index():
    if session and session.get('username') and session['username']!="":
        #return render_template('index.html',version=config["ACTUAL_VERSION"],session_username=session['username'])
        return render_template('index.html',version=os.getenv("ACTUAL_VERSION"),session_username=session['username'])
    else:
        return redirect("login")

@main.route("/index_classic")
def index_classic():
    return redirect(url_for("main.index"))

@main.route("/users_classic")
def users_classic():
    return redirect(url_for("main.users"))

@main.route("/logs_classic")
def logs_classic():
    return redirect(url_for("main.logs"))

@main.route("/datasetSecurityCounsel_classic")
def datasetSecurityCounsel_classic():
    return redirect(url_for("main.datasetSecurityCounsel"))

@main.route("/datasetGAResolutions_classic")
def datasetGAResolutions_classic():
    return redirect(url_for("main.datasetGAResolutions"))

####################################################################################################################
####################################################################################################################
############  USERS ROUTES
####################################################################################################################
####################################################################################################################


# route to display the user page
@main.route("/users")
def users():
    if session:
        if session['username']!="":
            return render_template('users.html',session_username=session['username'])
    else:
        return redirect("login")
    

# route providing data for the vue
@main.route("/usersVue")
def usersVue():
    
    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_users_collection"]
    
    # get all the logs
    my_users=my_collection.find()
        
    # just render the logs
    return json.loads(json_util.dumps(my_users))

@main.route("/usersVue/AddUser", methods=["POST"])
def usersVueAddUser():
    
    try :    
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_users_collection"]

        # converting password to array of bytes 
        pwd = generate_password_hash(request.form.get("password"))

        user = {
            "name": request.form.get("name"),
            "email": request.form.get("email"),
            "password": pwd,
            "role": request.form.get("role"),
        }
        
        # save the user in the database
        my_user=my_collection.insert_one(user)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"User " + str(my_user.inserted_id) + "  added to the system!!!")
        
        if (my_user.inserted_id):
            result={
                "status" : "OK",
                "message" : "User created!!!"
            }
            return jsonify(result)

        else :
            result={
                "status" : "NOK",
                "message" : "User not created!!!"
            }
            return jsonify(result)
        
    except:
        result={
            "status" : "NOK",
            "message" : "User not created!!!"
        }
        return jsonify(result)
        


@main.route("/usersVue/UpdateUser/<user_id>", methods=["PUT"])
def usersVueUpdateUser(user_id):

        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_users_collection"]

        my_collection.update_one(
            {'_id': ObjectId(user_id)}, 
                {"$set":
                    {
                        "name": request.form.get("name"),
                        "email": request.form.get("email"),
                        "role": request.form.get("role")
                    }
                }
            )
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"User " + user_id +  " updated!!!")
        
        # just render the users
        return jsonify(message="Record updated")


@main.route("/usersVue/DeleteUser", methods=["POST"])
def usersVueDeleteUser():

        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_users_collection"]

        user = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the user in the database
        my_collection.delete_one(user)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"User " + str(request.form.get("_id")) + "  deleted from the system!!!")
        
        # just render the users
        return jsonify(message="Record deleted")

####################################################################################################################
####################################################################################################################
############  LOG ROUTES
####################################################################################################################
####################################################################################################################


@main.route("/logs")
def logs():
    
    if session:
        if session['username']!="":
            #my_prefix=config["APP_PREFIX_VALUE"]
            my_prefix=os.getenv("APP_PREFIX_VALUE")
            return render_template('logs.html',session_username=session['username'],my_prefix=my_prefix)
    else:
        return redirect("login")
    

@main.route("/logsVue")
def logsVue():

    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_logs_collection"]
    
    # get all the logs
    my_logs=my_collection.find(sort=[( "date", -1 )])
        
    # just render the logs
    return json.loads(json_util.dumps(my_logs))    
    
####################################################################################################################
####################################################################################################################
############  FIELDS ROUTES
####################################################################################################################
####################################################################################################################    

@main.route("/fields", methods=["GET"])
def fields():

    if session:
        if session['username']!="":
            return render_template('fields.html',session_username=session['username'])
    else:
        return redirect("login")


# route providing data for the vue
@main.route("/fieldsVue")
def fieldsVue():

   
    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_fields_collection"]
    
    # get all the logs
    my_field=my_collection.find()
        
    # just render the logs
    return json.loads(json_util.dumps(my_field))


@main.route("/fieldsVue/DeleteField", methods=["POST"])
def fieldsVueDeleteField():
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_fields_collection"]

        field = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the field in the database
        my_collection.delete_one(field)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Field " + str(request.form.get("_id")) + "  deleted from the system!!!")
        
        # just render the users
        return jsonify(message="Record deleted")
    

@main.route("/fieldsVue/UpdateField/<field_id>", methods=["PUT"])
def fieldsVueUpdate(field_id):

        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_fields_collection"]

        my_collection.update_one(
            {'_id': ObjectId(field_id)}, 
                {"$set":
                    {
                        "name": request.form.get("name"),
                        "origin": request.form.get("origin"),
                        "recordid": request.form.get("recordid"),
                        "field": request.form.get("field"),
                        "subfield": request.form.get("subfield"),
                        "defaultvalue": request.form.get("defaultvalue")
                    }
                }
            )
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Field " + field_id +  " updated!!!")
        
        # just render the users
        return jsonify(message="Record updated")    
    
@main.route("/fieldsVue/AddField", methods=["POST"])
def fieldsVueAddField():

        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_fields_collection"]

        field = {
                "name": request.form.get("name"),
                "origin": request.form.get("origin"),
                "recordid": request.form.get("recordid"),
                "field": request.form.get("field"),
                "subfield": request.form.get("subfield"),
                "defaultvalue": request.form.get("defaultvalue")
        }
        
        # save the user in the database
        my_field=my_collection.insert_one(field)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Field " + str(my_field.inserted_id) + "  added to the system!!!")
        
        # just return the fields in json
        return json.loads(json_util.dumps(my_field.inserted_id))       

####################################################################################################################
####################################################################################################################
############  DATA MODELS ROUTES
####################################################################################################################
####################################################################################################################    


# route to display the datamodels page
@main.route("/dataModels")
def dataModels():
    
    if session:
        if session['username']!="":
            #my_prefix=config("APP_PREFIX_VALUE")
            return render_template('datamodels.html',session_username=session['username'])
    else:
        return redirect("login")
    

# route providing data for the vue
@main.route("/dataModelsVue")
def dataModelsVue():
    
    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_datamodels_collection"]
    
    # get all the logs
    my_field=my_collection.find()
        
    # just render the logs
    return json.loads(json_util.dumps(my_field))

# route providing data for the vue
@main.route("/fieldsForDataModelsVue")
def fieldsForDataModelsVue():

    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_fields_collection"]

    # get all the logs
    my_fields=my_collection.find()
        
    # just render the logs
    return json.loads(json_util.dumps(my_fields))
    
# route for the datamodels form
@main.route("/dataModelsVue/addDataModel", methods=["POST"])
def dataModelsVueAddDataModel():
    
    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_datamodels_collection"]

    datamodel = {
        "name":  request.form.get("name"),
        "listoffields": request.form.get("listoffields"),
        "isactive": request.form.get("isactive"),
    }
    
    # save the log in the database
    my_data_model=my_collection.insert_one(datamodel)
    
    # create log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"New Data model added to the system!!!")
    
    # just render the users
    return json.loads(json_util.dumps(my_data_model.inserted_id))     



@main.route("/dataModelsVue/deleteDataModel", methods=["POST"])
def dataModelSVueDeleteDataModel():
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_datamodels_collection"]

        field = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the field in the database
        my_collection.delete_one(field)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"DataModel " + str(request.form.get("_id")) + "  deleted from the system!!!")
        
        # just render the users
        return jsonify(message="Record deleted")
    

@main.route("/dataModelsVue/updateDataModel/<field_id>", methods=["PUT"])
def dataModelsVueUpdate(field_id):

        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_datamodels_collection"]

        my_collection.update_one(
            {'_id': ObjectId(field_id)}, 
                {"$set":
                    {
                        "name":  request.form.get("name"),
                        "listoffields": request.form.get("listoffields"),
                        "isactive": request.form.get("isactive"),
                    }
                }
            )
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"DataModel  " + field_id +  " updated!!!")
        
        # just render the users
        return jsonify(message="Record updated")   

####################################################################################################################
####################################################################################################################
############  LOGOUT ROUTE
####################################################################################################################
####################################################################################################################

@main.route('/logout')
def logout():
    # create log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Disconnected from the system!!!")
    
    # remove the username from the session if it is there
    session.pop('username', None)
    return redirect('login')


####################################################################################################################
####################################################################################################################
############  DATASET ROUTE
####################################################################################################################
####################################################################################################################


# route to display the datasets page
@main.route("/datasets")
def datasets():
    
    if session:
        if session['username']!="":
            return render_template('datasets.html',session_username=session['username'])
    else:
        return redirect("login")
    
    

# route providing data for the vue
@main.route("/datasetsVue")
def datasetsVue():

    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_datasets_collection"]
    
    # get all the logs
    my_field=my_collection.find()
        
    # just render the logs
    return json.loads(json_util.dumps(my_field))


# route providing data for the vue
@main.route("/datamodelsForDatasetsVue")
def datamodelsForDatasetsVue():

    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_datamodels_collection"]

    # get all the logs
    my_fields=my_collection.find({"isactive":"Yes"})
        
    # just render the logs
    return json.loads(json_util.dumps(my_fields))

# route for the datamodels form
@main.route("/datasetsVue/addDataset", methods=["POST"])
def datasetsVueAddDataset():
    
    my_database = my_client["DynamicListings"]  
    my_collection = my_database["dl_datasets_collection"]

    dataset = {
        "name":  request.form.get("name"),
        "datamodel": request.form.get("datamodel"),
        "headersvalues": request.form.get("headersvalues"),
        "numberofheaders": request.form.get("numberofheaders"),
    }
    
    # save the log in the database
    my_dataset=my_collection.insert_one(dataset)
    
    # create log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"New Dataset added to the system!!!")
    
    # just render the users
    return json.loads({json_util.dumps(my_dataset.inserted_id)})     


# route for the datamodels form
@main.route("/datasetsVue/executeDataset/<dataset_id>", methods=["POST"])
def datasetsVueExecuteDataset(dataset_id):
    
    # Definition of the collections
    my_database = my_client["DynamicListings"]  
    my_dataset = my_database["dl_datasets_collection"]
    my_datamodel = my_database["dl_datamodels_collection"]
    my_field = my_database["dl_fields_collection"]
    
    # Queries to get the dataset
    dataset = my_dataset.find_one({'_id': ObjectId(dataset_id)})
    
    # Results Object
    my_results={}
    my_results_record_global=[]
    
    # Queries to get the datamodel
    datamodel = my_datamodel.find_one({'_id': ObjectId(dataset["datamodel"])})

    # Extraction of the list of fields defined in the datamodel
    datamodel=json.loads(datamodel["listoffields"])
    
    for dm in datamodel:
        if dm["origin"]=="dlx":
            
            # extract the data based on the values from the fields 
            if (dm["field"]!="") and (dm["subfield"]!=""):
                try:
                    my_data= requests.get(config("BIB_PREFIX_VALUE") + dm["recordid"]  +"/fields/"+ dm["field"]  +"/0")
                    my_data=json.loads(my_data._content)
 
                    for subfield in my_data["data"]["subfields"]:
                        if subfield["code"]==dm["subfield"]:
                            
                            # Adding the day to the result
                            my_results_record={}
                            
                            # Storing the value provided by the API
                            my_results_record["field"]=dm["field"]
                            my_results_record["value"]=subfield["value"]
                            my_results_record["comment"]="ok"
                            my_results_record_global.append(my_results_record)

                    
                except:
                    pass
                
            else : 
                pass
                
        # create the global object + save
        date_of_the_day=today = str(date.today())
        my_results[date_of_the_day]=my_results_record_global
    
    # adding the results to the field results in the database
    my_dataset.update_one(
    {'_id': ObjectId(dataset_id)}, 
        {"$push":
            {
                "results":  my_results
            }
        }
    )
        
    # create log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Execution of the dataset : " + str(dataset_id))
    
    # just render the users
    return json.loads(json_util.dumps(dataset))    


@main.route("/dataset/extract/<dataset_id>/<type>")
def datasetExtract(dataset_id,type):
    if type=="2":
        
    
        # define and query the dataset
        my_database = my_client["dl"]
        my_dataset = my_database["dl_datasets_collection"]
        
        # Queries to get the dataset
        dataset = my_dataset.find_one({'_id': ObjectId(dataset_id)})
        
        filename="/extract_dataset.json"

        with open(filename, "w") as outfile:
            json.dump(json.loads(json_util.dumps(dataset)), outfile)

        return send_file(filename, mimetype='application/x-csv', download_name=filename, as_attachment=True)


@main.route("/datasetVue/deleteDataset", methods=["POST"])
def datasetVueDeleteDataset():
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_datasets_collection"]

        field = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the field in the database
        my_collection.delete_one(field)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Dataset " + str(request.form.get("_id")) + "  deleted from the system!!!")
        
        # just render the users
        return jsonify(message="Record deleted")
    
    
    
    
    

####################################################################################################################
####################################################################################################################
############  DATASET GA RESOLUTIONS ROUTE
####################################################################################################################
####################################################################################################################


@main.route("/delete_ga_listing", methods=["POST"])
def delete_ga_listing():
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_ga_res_data_collection"]

        record = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the user in the database
        my_collection.delete_one(record)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"GA Listing " + str(request.form.get("_id")) + "  deleted from the database!!!")
        
        # just render the users
        return jsonify(message="Record deleted")

# route to display the datamodels page
@main.route("/datasetGAResolutions")
def datasetGAResolutions():
    
    if session and session.get('username') and session['username']!="":
        return render_template('datasetgaresolutions.html',session_username=session['username'])
    else:
        return redirect("login")

# route to display the listings ID
@main.route("/getgalistingsId")
def get_ga_listings_Id():

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]

    # get all the listings_id
    my_field=my_collection.distinct("listing_id")

    # descending sort 
    my_fields=sorted(my_field,reverse=True)

    
    # just return the listings
    return json.loads(json_util.dumps(my_fields))      
    
# route to display the listings ID
@main.route("/getgalistings/<listing>", methods=["GET"])
def get_ga_listings(listing):

    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]

    # fetch records
    my_fields = list(my_collection.find({"listing_id": listing}))

    # sort by numeric part of Resolution, descending
    def extract_resolution_numeric_sort_key(res):
        if not isinstance(res, str):
            return 0
        import re
        match = re.search(r'(\d+)$', res)
        return int(match.group(1)) if match else 0

    my_fields.sort(
        key=lambda r: extract_resolution_numeric_sort_key(r.get("Resolution", "")),
        reverse=True
    )

    # just return the listings
    return json.loads(json_util.dumps(my_fields))
   

def extract_resolution_number(res):
    match = re.search(r'(\d+)$', res)
    return int(match.group(1)) if match else 0


def extract_resolution_numeric_sort_key(res):
    if not isinstance(res, str):
        return 0
    match = re.search(r'(\d+)', res[::-1])  # reverse + match = last number
    return int(match.group(1)[::-1]) if match else 0


@main.route("/render_meeting_ga/<codemeeting>/<language>", methods=["GET"])
def render_meeting_ga(codemeeting,language):
    
    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]

    # title
    Title_en=["Resolution No.","Plenary or Cttee","Agenda Item No","Meeting Record/ Date/ Vote","Draft","Title"]
    Title_fr=["No de résolution","Plénière ou Comité","No de l'ordre du jour","Compte rendu de séance / Date / Vote","Projet","Sujet"]
    Title_es=["Número de resolución", "Plenaria o Comisión", "Tema del programa", "Acta de la sesión/Fecha/Votación", "Proyecto de resolución", "Titulo"]
    
    if language=="EN":
        title=Title_en

    if language=="FR":
        title=Title_fr

    if language=="ES":
        title=Title_es


    # get all the listings_id
    my_records=my_collection.find({"listing_id":f"{codemeeting}"})

    
    data=[]
    # for record in my_records:
    for record in my_records:
        #print(record["Resolution"])
        data.append(record)
    sorted_data = sorted(data, key=lambda x: extract_resolution_numeric_sort_key(x["Resolution"]), reverse=True)    
    # just return the listings
    return render_template("render_ga.html",language=language,data=sorted_data,title=title)


# route to display the listings
@main.route("/exportjsonga/<meeting>", methods=["GET"])
def export_jsonga(meeting):

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]

    # get all the listings_id
    my_fields=my_collection.find({"listing_id": meeting},{'_id': 0}).sort('listing_id',-1)
    
    # just return the listings
    return json.loads(json_util.dumps(my_fields))  


@main.route("/render_meeting_json_ga/<codemeeting>/json/<language>", methods=["GET"])
def render_meeting_json_ga(codemeeting,language):

    language = language.upper()    

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]

    # get all the listings_id
    my_records=my_collection.find({"listing_id":f"{codemeeting}"}).sort("listing",-1)

    # Init our storage structures
    
    final={}
    my_index=0
    
    try:

        # Loop to feed our storage structure
        for data in my_records:
            print(data["Resolution"])
            recup_data={}# the display will take care of the selected language and check the availibity of the data before insert it to avoid error           

            #increment the index
            my_index+=1
            

            # Select the language
            if language=="EN":
                recup_data["Resolution No"]=data["Resolution_prefix_en"]+data["Resolution_en"]+data["Resolution_sufix_en"]
                recup_data["Plenary or Cttee"]=data["Plenary_en"]
                recup_data["Agenda Item No"]=data["Agenda_numbers_en"]
                recup_data["Meeting Record"]=data["Meeting_prefix_en"]+data["Meeting_en"]+data["Meeting_sufix_en"]
                recup_data["Date"]=data["date_en"]
                recup_data["Vote"]=data["Vote_prefix_en"]+data["Vote_en"]+data["Vote_sufix_en"]
                recup_data["Draft"]=data["Draft_Resolution_prefix_en"]+data["Draft_Resolution_en"]+data["Draft_Resolution_sufix_en"]
                recup_data["Topic"]=data["Title_en"]
                recup_data["Listing_id"]=data["listing_id"]
               
            # Select the language
            if language=="FR":
                recup_data["Resolution No"]=data["Resolution_prefix_fr"]+data["Resolution_fr"]+data["Resolution_sufix_fr"]
                recup_data["Plénière ou Comité"]=data["Plenary_fr"]
                recup_data["Numéro de point à l'ordre du jour"]=data["Agenda_numbers_fr"]
                recup_data["Procès-verbal"]=data["Meeting_prefix_fr"]+data["Meeting_fr"]+data["Meeting_sufix_fr"]
                recup_data["Date"]=data["date_fr"]
                recup_data["Vote"]=data["Vote_prefix_fr"]+data["Vote_fr"]+data["Vote_sufix_fr"]
                recup_data["Projet"]=data["Draft_Resolution_prefix_fr"]+data["Draft_Resolution_fr"]+data["Draft_Resolution_sufix_fr"]
                recup_data["Sujet"]=data["Title_fr"]   
                recup_data["Listing_id"]=data["listing_id"]

            # Select the language
            if language=="ES":
                recup_data["Resolution No"]=data["Resolution_prefix_es"]+data["Resolution_es"]+data["Resolution_sufix_es"]
                recup_data["Plenaria o Comité"]=data["Plenary_es"]
                recup_data["Número de Punto de Agenda"]=data["Agenda_numbers_es"]
                recup_data["Registro de Reunión"]=data["Meeting_prefix_fr"]+data["Meeting_fr"]+data["Meeting_sufix_fr"]
                recup_data["Fecha"]=data["date_es"]
                recup_data["Voto"]=data["Vote_prefix_es"]+data["Vote_es"]+data["Vote_sufix_es"]
                recup_data["Borrador"]=data["Draft_Resolution_prefix_es"]+data["Draft_Resolution_es"]+data["Draft_Resolution_sufix_es"]
                recup_data["Tema"]=data["Title_es"]   
                recup_data["Listing_id"]=data["listing_id"]
              

            # loading the values in the
            final[my_index]=recup_data
    except :
        print(data["meeting_record"])
        print("An exception occurred")
        pass

    # just return the listings
    return jsonify(final)

####################################################################################################################
####################################################################################################################
############  DATASET SECURITY COUNSEL ROUTE
####################################################################################################################
####################################################################################################################

# route to display the datamodels page
@main.route("/datasetSecurityCounsel")
def datasetSecurityCounsel():
    
    if session and session.get('username') and session['username']!="":
        return render_template('datasetsecuritycounsel.html',session_username=session['username'])
    else:
        return redirect("login")

@main.route("/displayDatasetSecurityCounsel/<year>")
def displayDatasetsSecurityCounsel(year):
        
        # call the data from the query
        results=query_security_counsel_dataset(year)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"A query for the security counsel has been executed for year " + str(year))
        
        # just render the users
        return jsonify({'results': results})
    
    
# route to display the listings
@main.route("/getsclistings/<meeting>", methods=["GET"])
def get_sc_listings_values(meeting):

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]
    
    # fetch records
    my_fields = list(my_collection.find({"listing_id": meeting}))

    # sort by meeting number then resumption
    my_fields.sort(
        key=lambda r: (extract_meeting_number(r["meeting_record"]), extract_resumption_number(r["meeting_record"])),
        reverse=True
    )

    # deduplicate by meeting number, keeping highest resumption
    unique_records = []
    seen = set()
    for rec in my_fields:
        num = extract_meeting_number(rec["meeting_record"])
        if num not in seen:
            unique_records.append(rec)
            seen.add(num)

    
    # just return the listings
    return json.loads(json_util.dumps(my_fields))  

# route to display the listings
@main.route("/exportjson/<meeting>", methods=["GET"])
def export_json(meeting):

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]

    # get all the listings_id
    my_fields=my_collection.find({"listing_id": meeting},{'_id': 0}).sort('meeting_record',-1)
    
    # just return the listings
    return json.loads(json_util.dumps(my_fields))  

# route to display the listings ID
@main.route("/getsclistingsId")
def get_sc_listings_Id():

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]

    # get all the listings_id
    my_field=my_collection.distinct("listing_id")
    
    # descending sort 
    my_fields=sorted(my_field,reverse=True)
    
    # just return the listings
    return json.loads(json_util.dumps(my_fields))  


@main.route("/update_sc_listing", methods=["PUT"])
def update_sc_listing():

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]
    my_languague_selected=request.form.get("languageSelected")
    
    # press release
    my_press_release_link_en=request.form.get("press_release_link_en")
    my_press_release_link_fr=request.form.get("press_release_link_fr")
    my_press_release_link_es=request.form.get("press_release_link_es")
    my_press_release_text_en=request.form.get("press_release_text_en")
    my_press_release_text_fr=request.form.get("press_release_text_fr")
    my_press_release_text_es=request.form.get("press_release_text_es")
    my_press_release_text_prefix_en=request.form.get("press_release_text_prefix_en")
    my_press_release_text_prefix_fr=request.form.get("press_release_text_prefix_fr")
    my_press_release_text_prefix_es=request.form.get("press_release_text_prefix_es")
    my_press_release_text_sufix_en=request.form.get("press_release_text_sufix_en")
    my_press_release_text_sufix_fr=request.form.get("press_release_text_sufix_fr")
    my_press_release_text_sufix_es=request.form.get("press_release_text_sufix_es")

    if (request.form.get("refresh")=="false"):
        my_refresh=False
    else:
        my_refresh=True
        
    recup=request.form.get("outcomes")
    recup=json.loads(recup)

    if my_languague_selected=="EN":
        my_collection.update_one(
            {'_id': ObjectId(request.form.get("_id"))}, 
                {"$set":
                    {
                        'meeting_record_en':request.form.get("meeting_record_en"),
                        'meeting_record_link':request.form.get("meeting_record_link"),
                        'date.0.value': request.form.get("date"),
                        'topic.0.value':request.form.get("topic"),
                        'outcomes':recup,                    
                        "refresh": my_refresh,
                        'press_release_link_en': my_press_release_link_en,
                        'press_release_text_en': my_press_release_text_en,
                        'press_release_text_sufix_en': my_press_release_text_sufix_en,
                        'press_release_text_prefix_en': my_press_release_text_prefix_en
                    }
                }
            )
        
    if my_languague_selected=="FR":
        my_collection.update_one(
            {'_id':   ObjectId(request.form.get("_id"))}, 
                {"$set":
                    {
                       'meeting_record_fr':request.form.get("meeting_record_fr"),
                        'meeting_record_link_fr':request.form.get("meeting_record_link_fr"),
                        'date.1.value': request.form.get("date"),
                        'topic.1.value':request.form.get("topic"),
                        'outcomes':recup,                          
                        "refresh": my_refresh,
                        'press_release_link_fr': my_press_release_link_fr,
                        'press_release_text_fr': my_press_release_text_fr,
                        'press_release_text_sufix_fr': my_press_release_text_sufix_fr,
                        'press_release_text_prefix_fr': my_press_release_text_prefix_fr
                    }
                }
            )
        
    if my_languague_selected=="ES":
        my_collection.update_one(
            {'_id':   ObjectId(request.form.get("_id"))}, 
                {"$set":
                    {
                       'meeting_record_es':request.form.get("meeting_record_es"),
                        'meeting_record_link_es':request.form.get("meeting_record_link_es"),
                        'date.2.value': request.form.get("date"),
                        'topic.2.value':request.form.get("topic"),
                        'outcomes':recup,                           
                        "refresh":my_refresh,
                        'press_release_link_es': my_press_release_link_es,
                        'press_release_text_es': my_press_release_text_es,
                        'press_release_text_sufix_es': my_press_release_text_sufix_es,
                        'press_release_text_prefix_es': my_press_release_text_prefix_es
                    }
                }
            )                    
    if my_languague_selected=="ES":            
        meeting=request.form.get("meeting_record_es")

    if my_languague_selected=="FR":            
        meeting=request.form.get("meeting_record_fr")
        
    if my_languague_selected=="EN":            
        meeting=request.form.get("meeting_record_en")
    
    # create log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Meeting record " + str(meeting) +  " updated!!!")
    
    
    
    # just render the users
    return jsonify(message="Record updated")


@main.route("/create_sc_listing", methods=["POST"])
def create_sc_listing():

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]
    
    # press release
    my_press_release_link_en=request.form.get("press_release_link_en")
    my_press_release_link_fr=request.form.get("press_release_link_fr")
    my_press_release_link_es=request.form.get("press_release_link_es")
    my_press_release_text_en=request.form.get("press_release_text_en")
    my_press_release_text_fr=request.form.get("press_release_text_fr")
    my_press_release_text_es=request.form.get("press_release_text_es")
    my_press_release_text_prefix_en=request.form.get("press_release_text_prefix_en")
    my_press_release_text_prefix_fr=request.form.get("press_release_text_prefix_fr")
    my_press_release_text_prefix_es=request.form.get("press_release_text_prefix_es")
    my_press_release_text_sufix_en=request.form.get("press_release_text_sufix_en")
    my_press_release_text_sufix_fr=request.form.get("press_release_text_sufix_fr")
    my_press_release_text_sufix_es=request.form.get("press_release_text_sufix_es")
    
    # language selected
    my_languague_selected=request.form.get("languageSelected")
    
    # meeting record
    my_meeting_recorden=request.form.get("meeting_recorden")
    my_meeting_recordfr=request.form.get("meeting_recordfr")
    my_meeting_recordes=request.form.get("meeting_recordes")

    
    # record link
    
    my_meeting_record_link=request.form.get("meeting_record_link")
    my_meeting_record_link_fr=request.form.get("meeting_record_link_fr")
    my_meeting_record_link_es=request.form.get("meeting_record_link_es")
    
    # refresh
    if (request.form.get("refresh")=="false"):
        my_refresh=False
    else:
        my_refresh=True

    # listing id
    my_listing_id=request.form.get("listing_id")
    
    # date
    my_date=[
        {"lang":my_languague_selected,"value":request.form.get("date")},
        {"lang":"","value":""},
        {"lang":"","value":""}
    ]
    
    # topic
    my_topic=[
        {"lang":my_languague_selected,"value":request.form.get("topic")},
        {"lang":"","value":""},
        {"lang":"","value":""}
    ]
    
    # outcomes
    recup=request.form.get("outcomes")
    my_outcomes=json.loads(recup)
    dataset={}

    if my_languague_selected=="EN":
        dataset={
                        'meeting_record_link':my_meeting_record_link, 
                        'meeting_record_link_fr':my_meeting_record_link_fr, 
                        'meeting_record_link_es':my_meeting_record_link_es, 
                        'listing_id': my_listing_id,        
                        'meeting_record_en':my_meeting_recorden,
                        'meeting_record_fr':my_meeting_recordfr,
                        'meeting_record_es':my_meeting_recordes,
                        'date':my_date,
                        'topic':my_topic,
                        'outcomes':my_outcomes,                    
                        "refresh": my_refresh,
                        'press_release_link_en': my_press_release_link_en,
                        'press_release_text_en': my_press_release_text_en,
                        'press_release_text_sufix_en': my_press_release_text_sufix_en,
                        'press_release_text_prefix_en': my_press_release_text_prefix_en
                }
        
    if my_languague_selected=="FR":
        dataset={
                        'meeting_record_link':my_meeting_record_link, 
                        'meeting_record_link_fr':my_meeting_record_link_fr, 
                        'meeting_record_link_es':my_meeting_record_link_es, 
                        'listing_id': my_listing_id,        
                        'meeting_record_en':my_meeting_recorden,
                        'meeting_record_fr':my_meeting_recordfr,
                        'meeting_record_es':my_meeting_recordes,
                        'date': my_date,
                        'topic':my_topic,
                        'outcomes':my_outcomes,                    
                        "refresh": my_refresh,
                        'press_release_link_fr': my_press_release_link_fr,
                        'press_release_text_fr': my_press_release_text_fr,
                        'press_release_text_sufix_fr': my_press_release_text_sufix_fr,
                        'press_release_text_prefix_fr': my_press_release_text_prefix_fr
                }
        
    if my_languague_selected=="ES":
        dataset={
                        'meeting_record_link':my_meeting_record_link, 
                        'meeting_record_link_fr':my_meeting_record_link_fr, 
                        'meeting_record_link_es':my_meeting_record_link_es, 
                        'listing_id': my_listing_id,        
                        'meeting_record_en':my_meeting_recorden,
                        'meeting_record_fr':my_meeting_recordfr,
                        'meeting_record_es':my_meeting_recordes,
                        'date': my_date,
                        'topic':my_topic,
                        'outcomes':my_outcomes,                    
                        "refresh": my_refresh,
                        'press_release_link_es': my_press_release_link_es,
                        'press_release_text_es': my_press_release_text_es,
                        'press_release_text_sufix_es': my_press_release_text_sufix_es,
                        'press_release_text_prefix_es': my_press_release_text_prefix_es 
                }
    
    # save the log in the database
    my_dataset=my_collection.insert_one(dataset)

    # create log
    if my_languague_selected=="EN":
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Meeting record " + str(my_meeting_recorden) +  " created!!!")
    
    if my_languague_selected=="FR":
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Meeting record " + str(my_meeting_recordfr) +  " created!!!")
    
    if my_languague_selected=="ES":
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"Meeting record " + str(my_meeting_recordes) +  " created!!!")
    
    
    # just render the users
    return jsonify(message="Record created")
    
    
@main.route("/delete_sc_listing", methods=["POST"])
def delete_sc_listing():
        
        my_database = my_client["DynamicListings"]  
        my_collection = my_database["dl_cd_data_collection"]

        record = {
            "_id": ObjectId(request.form.get("_id")),
        }
        
        # save the user in the database
        my_collection.delete_one(record)
        
        # create log
        add_log(datetime.datetime.now(tz=datetime.timezone.utc),session['username'],"SC Listing " + str(request.form.get("_id")) + "  deleted from the database!!!")
        
        # just render the users
        return jsonify(message="Record deleted")
    
def extract_meeting_number(record):
    """
    Extract numeric meeting number from strings like:
    'S/PV.9842' or 'S/PV.9842 (Resumption 1)'
    """
    match = re.search(r"S/PV\.(\d+)", record)
    return int(match.group(1)) if match else -1

def extract_resumption_number(record):
    """
    Extract resumption number if present, else 0
    'S/PV.9842' => 0
    'S/PV.9842 (Resumption 2)' => 2
    """
    match = re.search(r"\(Resumption (\d+)\)", record)
    return int(match.group(1)) if match else 0

@main.route("/render_meeting/<codemeeting>/<language>", methods=["GET"])
def render_meeting(codemeeting, language):
    
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]

    # titles
    titles = {
        "EN": ["Meeting Record","Date","Press Release","Topic","Security Council Outcome/ Vote","Outcome","Vote"],
        "FR": ["Comptes rendus de séance","Date","Communiqué de Presse","Sujet","Issue des délibérations/Vote","Résultat","Vote"],
        "ES": ["Acta de Sesión","Fecha","Comunicado de Prensa","Tema","Consejo de Seguridad Resultado/ Votación","Resultado","Votar"]
    }
    title = titles.get(language, titles["EN"])

    # fetch records
    raw_data = list(my_collection.find({"listing_id": codemeeting}))
    
    # Process the data to match template expectations
    my_fields = []
    for data in raw_data:
        processed_record = {}
        
        # Copy basic fields
        processed_record["meeting_record"] = data.get("meeting_record", "")
        processed_record["meeting_record_en"] = data.get("meeting_record_en", "")
        processed_record["meeting_record_fr"] = data.get("meeting_record_fr", "")
        processed_record["meeting_record_es"] = data.get("meeting_record_es", "")
        processed_record["listing_id"] = data.get("listing_id", "")
        processed_record["press_release"] = data.get("press_release", "")
        
        # Process press release text fields to match template expectations
        if data.get("press_release_text_en"):
            processed_record["press_release_text_en"] = {"value": data["press_release_text_en"]}
        if data.get("press_release_text_fr"):
            processed_record["press_release_text_fr"] = {"value": data["press_release_text_fr"]}
        if data.get("press_release_text_es"):
            processed_record["press_release_text_es"] = {"value": data["press_release_text_es"]}
            
        # Process press release prefix and suffix fields
        processed_record["press_release_text_prefix_en"] = data.get("press_release_text_prefix_en", "")
        processed_record["press_release_text_prefix_fr"] = data.get("press_release_text_prefix_fr", "")
        processed_record["press_release_text_prefix_es"] = data.get("press_release_text_prefix_es", "")
        processed_record["press_release_text_sufix_en"] = data.get("press_release_text_sufix_en", "")
        processed_record["press_release_text_sufix_fr"] = data.get("press_release_text_sufix_fr", "")
        processed_record["press_release_text_sufix_es"] = data.get("press_release_text_sufix_es", "")
            
        # Process meeting record links
        processed_record["meeting_record_link"] = data.get("meeting_record_link", "#")
        processed_record["meeting_record_link_fr"] = data.get("meeting_record_link_fr", "#")
        processed_record["meeting_record_link_es"] = data.get("meeting_record_link_es", "#")
        
        # Process press release links
        processed_record["press_release_link_en"] = data.get("press_release_link_en", "#")
        processed_record["press_release_link_fr"] = data.get("press_release_link_fr", "#")
        processed_record["press_release_link_es"] = data.get("press_release_link_es", "#")
        
        # Process date fields
        processed_record["date"] = data.get("date", [])
        
        # Process topic fields
        processed_record["topic"] = data.get("topic", [])
        
        # Process outcomes
        processed_record["outcomes"] = data.get("outcomes", [])
        
        my_fields.append(processed_record)

    # sort by meeting number then resumption
    my_fields.sort(
        key=lambda r: (extract_meeting_number(r["meeting_record"]), extract_resumption_number(r["meeting_record"])),
        reverse=True
    )

    # deduplicate by meeting number, keeping highest resumption
    unique_records = []
    seen = set()
    for rec in my_fields:
        num = extract_meeting_number(rec["meeting_record"])
        if num not in seen:
            unique_records.append(rec)
            seen.add(num)

    # year
    year = unique_records[0]["listing_id"][-4:] if unique_records else ""

    # debug
    print(my_fields)

    return render_template("render.html", language=language, data=my_fields, title=title, year=year)
# def render_meeting(codemeeting,language):
    
#     my_database=my_client["DynamicListings"]
#     my_collection = my_database["dl_cd_data_collection"]

#     # title
#     title=""
#     title_en=["Meeting Record","Date","Topic","Security Council Outcome/ Vote","Outcome","Vote"]
#     title_fr=["Comptes rendus de séance","Date","Sujet","Issue des délibérations/Vote","Résultat","Vote"]
#     title_es=["Acta de Sesión","Fecha","Tema","Consejo de Seguridad Resultado/ Votación","Resultado","Votar"]
    
#     if language=="EN":
#         title=title_en

#     if language=="FR":
#         title=title_fr

#     if language=="ES":
#         title=title_es


#     # get all the listings_id
#     my_records=my_collection.find({"listing_id":f"{codemeeting}"}).sort('meeting_record',-1)
    
#     data=[]
#     for record in my_records:
#         data.append(record)

#     year=data[0]["listing_id"][-4:]

#     print(data)

#     # just return the listings
#     return render_template("render.html",language=language,data=data,title=title,year=year)


@main.route("/render_meeting/<codemeeting>/json/<language>", methods=["GET"])
def render_meeting_json(codemeeting,language):

    language = language.upper()    

    my_database=my_client["DynamicListings"]
    my_collection = my_database["dl_cd_data_collection"]

    # get all the listings_id
    my_records=my_collection.find({"listing_id":f"{codemeeting}"}).sort('meeting_record',-1)
   
    # Init our storage structures
    print(f"Processing meeting: {codemeeting}, language: {language}")
    print(f"Found {my_collection.count_documents({'listing_id': f'{codemeeting}'})} records")
    
    final={}
    my_index=0
    
    try:
        # Loop to feed our storage structure
        for data in my_records:
            try:
                recup_data={}# the display will take care of the selected language and check the availibity of the data before insert it to avoid error           

                #increment the index
                my_index+=1
                
                # Id management
                # recup_data["_id"]=data["_id"]

                # Meeting record management
                if language=="EN":
                    if data.get("meeting_record_en"):
                        recup_data["meeting_record_en"]=data["meeting_record_en"]
                if language=="FR":
                    if data.get("meeting_record_fr"):
                        recup_data["meeting_record_fr"]=data["meeting_record_fr"]
                if language=="ES":
                    if data.get("meeting_record_es"):
                        recup_data["meeting_record_es"]=data["meeting_record_es"]
                        
                # Date management
                if "date" in data and data["date"] and len(data["date"]) > 0:
                    if language=="EN":
                        if data["date"][0]:
                            print(data["date"][0])
                            recup_data["date"]=data["date"][0]["value"]
                    if language=="FR":
                        if data["date"][1]:
                            print(data["date"][1])
                            recup_data["date"]=data["date"][1]["value"]
                    if language=="ES":
                        if data["date"][2]:
                            recup_data["date"]=data["date"][2]["value"]
                
                # Meeting Record Link management
                if language=="EN":
                    if "meeting_record_link" in data.keys():
                        print(data["meeting_record_link"])
                        recup_data["meeting_record_link"]=data["meeting_record_link"]
                if language=="FR":
                    if "meeting_record_link_fr" in data.keys():
                        recup_data["meeting_record_link_fr"]=data["meeting_record_link_fr"]
                if language=="ES":
                    if "meeting_record_link_es" in data.keys():
                        recup_data["meeting_record_link_es  "]=data["meeting_record_link_es"]        
                    
                # listing Id management    
                if data.get("listing_id"):   
                    recup_data["listing_id"]=data["listing_id"]    
                    
                # Outcomes Vote Management
                if "outcomes" in data and data["outcomes"] and len(data["outcomes"]) > 0:
                    if data["outcomes"][0].get("outcome_vote"):
                        recup_data["outcome_vote"]=data["outcomes"][0]["outcome_vote"]  
                
                # Outcome Text Management
                if "outcomes" in data and data["outcomes"] and len(data["outcomes"]) > 0:
                    if language=="EN":
                        # if data["outcomes"][0]["outcome"][0]["outcome_text"]:
                        recup_data["outcome_text"]=data["outcomes"][0]["outcome"][0].get("outcome_text", "")
                    if language=="FR":
                        # if data["outcomes"][0]["outcome"][1]["outcome_text"]:
                        recup_data["outcome_text"]=data["outcomes"][0]["outcome"][1].get("outcome_text", "")
                    if language=="ES":
                        # if data["outcomes"][0]["outcome"][2]["outcome_text"]:
                        recup_data["outcome_text"]=data["outcomes"][0]["outcome"][2].get("outcome_text", "")        
                
                # Outcome Text Link Management
                if "outcomes" in data and data["outcomes"] and len(data["outcomes"]) > 0:
                    if language=="EN":
                        # if data["outcomes"][0]["outcome"][0]["outcome_text_link"]:
                        recup_data["outcome_link"]=data["outcomes"][0]["outcome"][0].get("outcome_text_link", "")
                    if language=="FR":
                        # if data["outcomes"][0]["outcome"][1]["outcome_text_link"]:
                        recup_data["outcome_link"]=data["outcomes"][0]["outcome"][1].get("outcome_text_link", "")
                    if language=="ES":
                        # if data["outcomes"][0]["outcome"][2]["outcome_text_link"]:
                        recup_data["outcome_link"]=data["outcomes"][0]["outcome"][2].get("outcome_text_link", "")       
                
                # Topic Management
                if "topic" in data and data["topic"] and len(data["topic"]) > 0:
                    if language=="EN":
                        if data["topic"][0].get("value"):
                            recup_data["topic"]=data["topic"][0]["value"]
                    if language=="FR":
                        if data["topic"][1].get("value"):
                            recup_data["topic"]=data["topic"][1]["value"]
                    if language=="ES":
                        if data["topic"][2].get("value"):
                            recup_data["topic"]=data["topic"][2]["value"]                     
                        
                        
                # meeting record per language
                if language=="EN":
                    if data.get("meeting_record_en"):
                        recup_data["meeting_record_en"]=data["meeting_record_en"]
                
                if language=="FR":
                    if data.get("meeting_record_fr"):
                        recup_data["meeting_record_fr"]=data["meeting_record_fr"]
                
                if language=="ES":
                    if data.get("meeting_record_es"):
                        recup_data["meeting_record_es"]=data["meeting_record_es"]
                        
                
                # adding press release link
                if language=="EN":
                    if data.get("press_release_link_en"):
                        recup_data["press_release_link_en"]=data["press_release_link_en"]
                
                if language=="FR":
                    if data.get("press_release_link_fr"):
                        recup_data["press_release_link_fr"]=data["press_release_link_fr"]
                
                if language=="ES":
                    if data.get("press_release_link_es"):
                        recup_data["press_release_link_es"]=data["press_release_link_es"]

                # adding press release text
                if language=="EN":
                    if data.get("press_release_text_en"):
                        recup_data["press_release_text_en"]=data["press_release_text_en"]
                
                if language=="FR":
                    if data.get("press_release_text_fr"):
                        recup_data["press_release_text_fr"]=data["press_release_text_fr"]
                
                if language=="ES":
                    if data.get("press_release_text_es"):
                        recup_data["press_release_text_es"]=data["press_release_text_es"]

                # adding press release prefix
                if language=="EN":
                    if data.get("press_release_text_prefix_en"):
                        recup_data["press_release_text_prefix_en"]=data["press_release_text_prefix_en"]
                
                if language=="FR":
                    if data.get("press_release_text_prefix_fr"):
                        recup_data["press_release_text_prefix_fr"]=data["press_release_text_prefix_fr"]
                
                if language=="ES":
                    if data.get("press_release_text_prefix_es"):
                        recup_data["press_release_text_prefix_es"]=data["press_release_text_prefix_es"]

                # adding press release sufix
                if language=="EN":
                    if data.get("press_release_text_sufix_en"):
                        recup_data["press_release_text_sufix_en"]=data["press_release_text_sufix_en"]
                
                if language=="FR":
                    if data.get("press_release_text_sufix_fr"):
                        recup_data["press_release_text_sufix_fr"]=data["press_release_text_sufix_fr"]
                
                if language=="ES":
                    if data.get("press_release_text_sufix_es"):
                        recup_data["press_release_text_sufix_es"]=data["press_release_text_sufix_es"]

                # loading the values in the
                final[my_index]=recup_data

            except Exception as e:
                print(f"Error processing record {data.get('meeting_record', 'unknown')}: {str(e)}")
                continue
    except Exception as e:
        print(f"Error in render_meeting_json: {str(e)}")
        return jsonify({"error": "Failed to process data", "details": str(e)})

    # just return the listings
    print(f"Returning {len(final)} processed records")
    return jsonify(final)

# route to display the user page
@main.route("/refresh_data", methods=["POST"])
def refresh_data():
    if session:
        if session['username']!="":
            
            # logic to calsl the function to refresh the data
            my_year=request.form.get("year")
            my_month=request.form.get("month")
            try:
                refresh_scmo(my_year,my_month)
                return jsonify(message="The collection has been updated!!!")
            except:
                return jsonify(message="The collection has not been updated!!!")
            #refresh_scmo(int(my_year),int(my_month))
    else:
        # user not authentificated
        return redirect("login")

# route to display the user page
@main.route("/refresh_data_ga", methods=["POST"])
def refresh_data_ga():
    if session:
        if session['username']!="":
            
            # logic to calsl the function to refresh the data
            my_session=request.form.get("session")
            my_year=request.form.get("year")
            my_month=request.form.get("month")
            print(my_session,my_year,my_month)
            try:
                execute_refresh_ga(my_session,my_year,my_month)
                return jsonify(message="The collection has been updated!!!")
            except:
                return jsonify(message="The collection has not been updated!!!")
    else:
        # user not authentificated
        return redirect("login")

def _ga_listing_field_names():
    langs = ("en", "fr", "es")
    fields = (
        "Resolution_prefix", "Resolution", "Resolution_sufix", "Resolution_link",
        "Plenary_prefix", "Plenary", "Plenary_sufix",
        "Agenda_numbers_prefix", "Agenda_numbers", "Agenda_numbers_sufix",
        "Meeting_prefix", "Meeting", "Meeting_sufix", "Meeting_link",
        "Draft_Resolution_prefix", "Draft_Resolution", "Draft_Resolution_sufix", "Draft_Resolution_link",
        "Title_prefix", "Title", "Title_sufix",
        "date",
        "Vote_prefix", "Vote", "Vote_sufix", "Vote_link",
    )
    names = []
    for base in fields:
        for lang in langs:
            names.append(f"{base}_{lang}")
    return names


def _empty_ga_listing_document():
    doc = {name: "" for name in _ga_listing_field_names()}
    doc["Resolution"] = ""
    doc["refresh"] = True
    doc["listing_id"] = ""
    return doc


@main.route("/create_ga_listing", methods=["POST"])
def create_ga_listing():
    if not session or not session.get("username"):
        return redirect("login")

    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]
    my_language_selected = request.form.get("languageSelected")
    my_listing_id = request.form.get("listing_id")
    my_refresh = request.form.get("refresh") != "false"

    if not my_listing_id:
        return jsonify(message="Listing id is required."), 400

    dataset = _empty_ga_listing_document()
    dataset["listing_id"] = my_listing_id
    dataset["refresh"] = my_refresh

    lang_suffix = {"EN": "en", "FR": "fr", "ES": "es"}.get(my_language_selected)
    if not lang_suffix:
        return jsonify(message="Unsupported language."), 400

    for name in _ga_listing_field_names():
        if name.endswith(f"_{lang_suffix}"):
            dataset[name] = request.form.get(name) or ""

    resolution = dataset.get(f"Resolution_{lang_suffix}") or ""
    if not resolution:
        return jsonify(message="Resolution symbol is required."), 400

    dataset["Resolution"] = resolution
    for lang in ("en", "fr", "es"):
        key = f"Resolution_{lang}"
        if not dataset.get(key):
            dataset[key] = resolution
        link_key = f"Resolution_link_{lang}"
        if not dataset.get(link_key) and resolution:
            dataset[link_key] = "https://docs.un.org/" + resolution

    if my_collection.find_one({"Resolution": resolution}):
        return jsonify(message=f"Record already exists for {resolution}."), 409

    my_collection.insert_one(dataset)
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        f"GA resolution {resolution} created in {my_listing_id}",
    )
    return jsonify(message="Record created")


# route to update the GA listing
@main.route("/update_ga_listing", methods=["PUT"])
def update_ga_listing():
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]
    my_language_selected = request.form.get("languageSelected")
    my_id = request.form.get("_id")
    my_listing_id = request.form.get("listing_id")
    my_refresh = request.form.get("refresh") != "false"

    update_fields = {}
    if my_language_selected == "EN":
        update_fields = {
            'Resolution_prefix_en': request.form.get('Resolution_prefix_en'),
            'Resolution_en': request.form.get('Resolution_en'),
            'Resolution_sufix_en': request.form.get('Resolution_sufix_en'),
            'Plenary_en': request.form.get('Plenary_en'),
            'Agenda_numbers_en': request.form.get('Agenda_numbers_en'),
            'Meeting_prefix_en': request.form.get('Meeting_prefix_en'),
            'Meeting_en': request.form.get('Meeting_en'),
            'Meeting_sufix_en': request.form.get('Meeting_sufix_en'),
            'Draft_Resolution_prefix_en': request.form.get('Draft_Resolution_prefix_en'),
            'Draft_Resolution_en': request.form.get('Draft_Resolution_en'),
            'Draft_Resolution_sufix_en': request.form.get('Draft_Resolution_sufix_en'),
            'Title_prefix_en': request.form.get('Title_prefix_en'),
            'Title_en': request.form.get('Title_en'),
            'Title_sufix_en': request.form.get('Title_sufix_en'),
            'date_en': request.form.get('date_en'),           
            'Resolution_link_en': request.form.get('Resolution_link_en', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }
    # French
    elif my_language_selected == "FR":
        update_fields = {
            'Resolution_prefix_fr': request.form.get('Resolution_prefix_fr'),
            'Resolution_fr': request.form.get('Resolution_fr'),
            'Resolution_sufix_fr': request.form.get('Resolution_sufix_fr'),
            'Plenary_fr': request.form.get('Plenary_fr'),
            'Agenda_numbers_fr': request.form.get('Agenda_numbers_fr'),
            'Meeting_prefix_fr': request.form.get('Meeting_prefix_fr'),
            'Meeting_fr': request.form.get('Meeting_fr'),
            'Meeting_sufix_fr': request.form.get('Meeting_sufix_fr'),
            'Draft_Resolution_prefix_fr': request.form.get('Draft_Resolution_prefix_fr'),
            'Draft_Resolution_fr': request.form.get('Draft_Resolution_fr'),
            'Draft_Resolution_sufix_fr': request.form.get('Draft_Resolution_sufix_fr'),
            'Title_prefix_fr': request.form.get('Title_prefix_fr'),
            'Title_fr': request.form.get('Title_fr'),
            'Title_sufix_fr': request.form.get('Title_sufix_fr'),
            'date_fr': request.form.get('date_fr'),
            'Resolution_link_fr': request.form.get('Resolution_link_fr', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }
    # Spanish
    elif my_language_selected == "ES":
        update_fields = {
            'Resolution_prefix_es': request.form.get('Resolution_prefix_es'),
            'Resolution_es': request.form.get('Resolution_es'),
            'Resolution_sufix_es': request.form.get('Resolution_sufix_es'),
            'Plenary_es': request.form.get('Plenary_es'),
            'Agenda_numbers_es': request.form.get('Agenda_numbers_es'),
            'Meeting_prefix_es': request.form.get('Meeting_prefix_es'),
            'Meeting_es': request.form.get('Meeting_es'),
            'Meeting_sufix_es': request.form.get('Meeting_sufix_es'),
            'Draft_Resolution_prefix_es': request.form.get('Draft_Resolution_prefix_es'),
            'Draft_Resolution_es': request.form.get('Draft_Resolution_es'),
            'Draft_Resolution_sufix_es': request.form.get('Draft_Resolution_sufix_es'),
            'Title_prefix_es': request.form.get('Title_prefix_es'),
            'Title_es': request.form.get('Title_es'),
            'Title_sufix_es': request.form.get('Title_sufix_es'),
            'date_es': request.form.get('date_es'),
            'Resolution_link_es': request.form.get('Resolution_link_es', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }

    my_collection.update_one({'_id': ObjectId(my_id)}, {"$set": update_fields})

    # Log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc), session.get('username', 'unknown'), f"GA Listing {my_listing_id} updated!")
    return jsonify(message="GA record updated")


# route to update the GA listing (mirroring update_sc_listing)
@main.route("/update_ga_listings", methods=["PUT"])
def update_ga_listings():
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_ga_res_data_collection"]
    my_language_selected = request.form.get("languageSelected")
    my_id = request.form.get("_id")
    my_listing_id = request.form.get("listing_id")
    my_refresh = request.form.get("refresh") != "false"

    update_fields = {}
    # English
    if my_language_selected == "EN":
        update_fields = {
            'Resolution_prefix_en': request.form.get('Resolution_prefix_en'),
            'Resolution_en': request.form.get('Resolution_en'),
            'Resolution_sufix_en': request.form.get('Resolution_sufix_en'),
            'Plenary_en': request.form.get('Plenary_en'),
            'Agenda_numbers_en': request.form.get('Agenda_numbers_en'),
            'Meeting_prefix_en': request.form.get('Meeting_prefix_en'),
            'Meeting_en': request.form.get('Meeting_en'),
            'Meeting_sufix_en': request.form.get('Meeting_sufix_en'),
            'Draft_Resolution_prefix_en': request.form.get('Draft_Resolution_prefix_en'),
            'Draft_Resolution_en': request.form.get('Draft_Resolution_en'),
            'Draft_Resolution_sufix_en': request.form.get('Draft_Resolution_sufix_en'),
            'Title_prefix_en': request.form.get('Title_prefix_en'),
            'Title_en': request.form.get('Title_en'),
            'Title_sufix_en': request.form.get('Title_sufix_en'),
            'date_en': request.form.get('date_en'),
            'Resolution_link_en': request.form.get('Resolution_link_en', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }
    # French
    elif my_language_selected == "FR":
        update_fields = {
            'Resolution_prefix_fr': request.form.get('Resolution_prefix_fr'),
            'Resolution_fr': request.form.get('Resolution_fr'),
            'Resolution_sufix_fr': request.form.get('Resolution_sufix_fr'),
            'Plenary_fr': request.form.get('Plenary_fr'),
            'Agenda_numbers_fr': request.form.get('Agenda_numbers_fr'),
            'Meeting_prefix_fr': request.form.get('Meeting_prefix_fr'),
            'Meeting_fr': request.form.get('Meeting_fr'),
            'Meeting_sufix_fr': request.form.get('Meeting_sufix_fr'),
            'Draft_Resolution_prefix_fr': request.form.get('Draft_Resolution_prefix_fr'),
            'Draft_Resolution_fr': request.form.get('Draft_Resolution_fr'),
            'Draft_Resolution_sufix_fr': request.form.get('Draft_Resolution_sufix_fr'),
            'Title_prefix_fr': request.form.get('Title_prefix_fr'),
            'Title_fr': request.form.get('Title_fr'),
            'Title_sufix_fr': request.form.get('Title_sufix_fr'),
            'date_fr': request.form.get('date_fr'),
            'Resolution_link_fr': request.form.get('Resolution_link_fr', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }
    # Spanish
    elif my_language_selected == "ES":
        update_fields = {
            'Resolution_prefix_es': request.form.get('Resolution_prefix_es'),
            'Resolution_es': request.form.get('Resolution_es'),
            'Resolution_sufix_es': request.form.get('Resolution_sufix_es'),
            'Plenary_es': request.form.get('Plenary_es'),
            'Agenda_numbers_es': request.form.get('Agenda_numbers_es'),
            'Meeting_prefix_es': request.form.get('Meeting_prefix_es'),
            'Meeting_es': request.form.get('Meeting_es'),
            'Meeting_sufix_es': request.form.get('Meeting_sufix_es'),
            'Draft_Resolution_prefix_es': request.form.get('Draft_Resolution_prefix_es'),
            'Draft_Resolution_es': request.form.get('Draft_Resolution_es'),
            'Draft_Resolution_sufix_es': request.form.get('Draft_Resolution_sufix_es'),
            'Title_prefix_es': request.form.get('Title_prefix_es'),
            'Title_es': request.form.get('Title_es'),
            'Title_sufix_es': request.form.get('Title_sufix_es'),
            'date_es': request.form.get('date_es'),
            'Resolution_link_es': request.form.get('Resolution_link_es', ''),
            'refresh': my_refresh,
            'listing_id': my_listing_id
        }

    my_collection.update_one({'_id': ObjectId(my_id)}, {"$set": update_fields})

    # Log
    add_log(datetime.datetime.now(tz=datetime.timezone.utc), session.get('username', 'unknown'), f"GA Listing {my_listing_id} updated!")
    return jsonify(message="GA record updated")
####################################################################################################################
# Security Council Veto (app-managed; collection dl_veto_data_collection)
####################################################################################################################

def _veto_sort_key(record):
    sort_date = (record.get("sort_date") or "").strip()
    if len(sort_date) >= 10:
        try:
            return datetime.datetime.strptime(sort_date[:10], "%Y-%m-%d")
        except ValueError:
            pass
    return datetime.datetime.min


@main.route("/datasetSCVeto")
def dataset_sc_veto():
    if session and session.get("username"):
        return render_template("datasetscveto.html", session_username=session["username"])
    return redirect("login")


@main.route("/getvetolistingsId")
def get_veto_listings_id():
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    my_fields = sorted(my_collection.distinct("listing_id"), reverse=True)
    return json.loads(json_util.dumps(my_fields))


@main.route("/getvetolistings/<listing>", methods=["GET"])
def get_veto_listings(listing):
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    my_fields = list(my_collection.find({"listing_id": listing}))
    my_fields.sort(key=_veto_sort_key, reverse=True)
    return json.loads(json_util.dumps(my_fields))


@main.route("/exportjsonveto/<meeting>", methods=["GET"])
def export_json_veto(meeting):
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    rows = list(my_collection.find({"listing_id": meeting}, {"_id": 0}))
    rows.sort(key=_veto_sort_key, reverse=True)
    return json.loads(json_util.dumps(rows))


@main.route("/render_meeting_veto/<codemeeting>/<language>", methods=["GET"])
def render_meeting_veto(codemeeting, language):
    language = language.upper()
    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    records = list(my_collection.find({"listing_id": codemeeting}))
    records.sort(key=_veto_sort_key, reverse=True)

    meta = {
        "EN": {
            "page_title": "Veto List<br>(in reverse chronological order)",
            "footer_note": (
                'Prepared and maintained by the Dag Hammarskj&#246;ld Library. '
                'Data from 1946-2004 were taken from document '
                '<a target="_top" href="http://undocs.org/A/58/47(SUPP)">A/58/47</a>, Annex III.<br>'
                '* source: "Peace and Security Data Hub: Security Council Data - Vetoes Since 1946"; '
                'most are veto of paragraphs or amendments, see meeting records for details.'
            ),
            "columns": [
                {"width": "15%", "label": "Date"},
                {"width": "15%", "label": "Draft"},
                {"width": "20%", "label": "Written<br>Record"},
                {"width": "30%", "label": "Agenda Item"},
                {"width": "20%", "label": "Permanent<br>Member Casting<br>Negative Vote"},
            ],
            "suffix": "en",
        },
        "FR": {
            "page_title": "Liste des vetos<br>(ordre chronologique inverse)",
            "footer_note": (
                'Les donn&eacute;es de 1946-2004 sont extraites du rapport '
                '<a target="_top" href="http://undocs.org/A/58/47(SUPP)">A/58/47</a>, annexe III.<br>'
                '* source: "Peace and Security Data Hub: Security Council Data - Vetoes Since 1946"; '
                'la plupart sont des veto sur des paragraphes ou des amendements, '
                'voir les comptes rendus des r&eacute;unions pour plus de d&eacute;tails'
            ),
            "columns": [
                {"width": "15%", "label": "Date"},
                {"width": "15%", "label": "Projet de r&eacute;solution"},
                {"width": "20%", "label": "Proc&egrave;s-verbal"},
                {"width": "30%", "label": "Question"},
                {"width": "20%", "label": "Membre(s) permanent(s) ayant&nbsp;vot&eacute;&nbsp;contre"},
            ],
            "suffix": "fr",
        },
        "ES": {
            "page_title": "Lista de Veto<br>(clasificados por orden cronol&oacute;gico inverso)",
            "footer_note": (
                'Lista preparada y actualizada por la Biblioteca Dag Hammarskj&#246;ld. '
                'La informaci&oacute;n que figura desde 1946 a 2004 se obtuvo del documento '
                '<a target="_top" href="http://undocs.org/es/A/58/47(SUPP)">A/58/47</a>, Anexo III.<br>'
                '* fuente: "Peace and Security Data Hub: Security Council Data - Vetoes desde 1946"; '
                'la mayor&iacute;a son vetos de p&aacute;rrafos y/o enmiendas, '
                'para informaci&oacute;n detallada, consulte las actas de las reuniones.'
            ),
            "columns": [
                {"width": "15%", "label": "Fecha"},
                {"width": "15%", "label": "Proyecto"},
                {"width": "20%", "label": "Acta de sesi&oacute;n<br>Registro escrito"},
                {"width": "30%", "label": "Tema"},
                {"width": "20%", "label": "Miembros permanentes que votaron en contra"},
            ],
            "suffix": "es",
        },
    }
    lang_meta = meta.get(language, meta["EN"])
    suffix = lang_meta["suffix"]

    display_rows = []
    for record in records:
        cells = {
            col: compose_veto_cell_html(record, col, suffix) for col in VETO_COLUMN_ORDER
        }
        display_rows.append({"cells": cells})

    return render_template(
        "render_veto.html",
        page_title=lang_meta["page_title"],
        footer_note=lang_meta["footer_note"],
        column_headers=lang_meta["columns"],
        data=display_rows,
    )


@main.route("/create_veto_listing", methods=["POST"])
def create_veto_listing():
    if not session or not session.get("username"):
        return redirect("login")

    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    language_selected = request.form.get("languageSelected")
    listing_id = request.form.get("listing_id") or VETO_DEFAULT_LISTING_ID

    lang_suffix = {"EN": "en", "FR": "fr", "ES": "es"}.get(language_selected)
    if not lang_suffix:
        return jsonify(message="Unsupported language."), 400

    dataset = _empty_veto_document()
    dataset["listing_id"] = listing_id
    for name in _veto_per_lang_field_names():
        if name.endswith(f"_{lang_suffix}"):
            dataset[name] = request.form.get(name) or ""

    veto_id = (request.form.get("Veto_id") or "").strip()
    if not veto_id:
        return jsonify(message="Record id (Veto_id) is required."), 400

    dataset["Veto_id"] = veto_id
    dataset["sort_date"] = (request.form.get("sort_date") or "").strip()

    if my_collection.find_one({"Veto_id": veto_id, "listing_id": listing_id}):
        return jsonify(message=f"Record already exists for {veto_id}."), 409

    my_collection.insert_one(dataset)
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        f"SC Veto record {veto_id} created in {listing_id}",
    )
    return jsonify(message="Record created")


@main.route("/update_veto_listing", methods=["PUT"])
def update_veto_listing():
    if not session or not session.get("username"):
        return redirect("login")

    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    language_selected = request.form.get("languageSelected")
    record_id = request.form.get("_id")
    listing_id = request.form.get("listing_id")

    lang_suffix = {"EN": "en", "FR": "fr", "ES": "es"}.get(language_selected)
    if not lang_suffix or not record_id:
        return jsonify(message="Invalid update request."), 400

    update_fields = {"listing_id": listing_id}
    for name in _veto_per_lang_field_names():
        if name.endswith(f"_{lang_suffix}"):
            update_fields[name] = request.form.get(name) or ""

    sort_date = request.form.get("sort_date")
    if sort_date is not None:
        update_fields["sort_date"] = sort_date.strip()

    my_collection.update_one(
        {"_id": ObjectId(record_id)},
        {"$set": update_fields, "$unset": veto_legacy_html_field_unset()},
    )
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        f"SC Veto listing {listing_id} updated",
    )
    return jsonify(message="Veto record updated")


@main.route("/delete_veto_listing", methods=["POST"])
def delete_veto_listing():
    if not session or not session.get("username"):
        return redirect("login")

    my_database = my_client["DynamicListings"]
    my_collection = my_database["dl_veto_data_collection"]
    record_id = request.form.get("_id")
    if not record_id:
        return jsonify(message="Record id required."), 400

    my_collection.delete_one({"_id": ObjectId(record_id)})
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        f"SC Veto record {record_id} deleted",
    )
    return jsonify(message="Record deleted")


@main.route("/import_veto_from_html", methods=["POST"])
def import_veto_from_html():
    if not session or not session.get("username"):
        return jsonify(message="Sign in required."), 401

    listing_id = (request.form.get("listing_id") or VETO_DEFAULT_LISTING_ID).strip()
    dry_run = request.form.get("dry_run") in ("1", "true", "on", "yes")
    on_conflict = (request.form.get("on_conflict") or "skip").strip().lower()
    if on_conflict not in ("skip", "update", "duplicate"):
        if request.form.get("force") in ("1", "true", "on", "yes"):
            on_conflict = "duplicate"
        else:
            on_conflict = "skip"

    en_upload = request.files.get("en")
    fr_upload = request.files.get("fr")
    es_upload = request.files.get("es")
    if not en_upload or not fr_upload or not es_upload:
        return jsonify(message="Upload all three files: EN, FR, and ES HTML tables."), 400

    try:
        en_content = en_upload.read().decode("utf-8", errors="replace")
        fr_content = fr_upload.read().decode("utf-8", errors="replace")
        es_content = es_upload.read().decode("utf-8", errors="replace")
    except Exception:
        return jsonify(message="Could not read one or more uploaded files."), 400

    if not en_content.strip() or not fr_content.strip() or not es_content.strip():
        return jsonify(message="One or more uploaded files are empty."), 400

    my_collection = my_client["DynamicListings"]["dl_veto_data_collection"]
    replace_listing = request.form.get("replace_listing") in ("1", "true", "on", "yes")
    deleted = 0
    if replace_listing and not dry_run:
        deleted = my_collection.delete_many({"listing_id": listing_id}).deleted_count

    stats = import_veto_records_from_html_contents(
        my_collection,
        en_content=en_content,
        fr_content=fr_content,
        es_content=es_content,
        listing_id=listing_id,
        dry_run=dry_run,
        on_conflict=on_conflict,
    )

    action = "Dry run" if dry_run else "Import"
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        (
            f"Veto HTML {action} for {listing_id} ({on_conflict}): parsed={stats['parsed']} "
            f"inserted={stats['inserted']} updated={stats['updated']} "
            f"skipped={stats['skipped']} errors={stats['errors']}"
        ),
    )

    would = "would be " if dry_run else ""
    replace_note = ""
    if replace_listing:
        replace_note = (
            f" {'Would delete' if dry_run else 'Deleted'} {deleted} existing row(s) for this listing before import. "
        )
    return jsonify(
        message=(
            f"{action} complete ({on_conflict}):{replace_note} {stats['parsed']} rows parsed, "
            f"{stats['inserted']} {would}inserted, {stats['updated']} {would}updated, "
            f"{stats['skipped']} skipped, {stats['errors']} errors."
        ),
        stats=stats,
        dry_run=dry_run,
        on_conflict=on_conflict,
        replace_listing=replace_listing,
        deleted=deleted,
    )


_VETO_BULK_PREVIEW_SESSION_KEY = "veto_bulk_preview_approved"


def _veto_bulk_params_from_form():
    return {
        "listing_id": (request.form.get("listing_id") or VETO_DEFAULT_LISTING_ID).strip(),
        "column": (request.form.get("column") or "").strip(),
        "language": (request.form.get("language") or "en").strip().lower(),
        "part": (request.form.get("part") or "all").strip().lower(),
        "find": request.form.get("find") or "",
        "replace": request.form.get("replace") or "",
    }


@main.route("/bulk_update_veto", methods=["POST"])
def bulk_update_veto():
    if not session or not session.get("username"):
        return jsonify(message="Sign in required."), 401

    params = _veto_bulk_params_from_form()
    listing_id = params["listing_id"]
    column = params["column"]
    language = params["language"]
    part = params["part"]
    find_value = params["find"]
    replace_value = params["replace"]
    dry_run = request.form.get("dry_run") in ("1", "true", "on", "yes")

    if not dry_run:
        approved = session.get(_VETO_BULK_PREVIEW_SESSION_KEY)
        if not approved:
            return (
                jsonify(
                    message="Run Preview matches with these settings before applying updates.",
                    preview_required=True,
                ),
                400,
            )
        for key in ("listing_id", "column", "language", "part", "find", "replace"):
            if approved.get(key) != params.get(key):
                return (
                    jsonify(
                        message="Preview is out of date. Run Preview matches again, then apply.",
                        preview_stale=True,
                    ),
                    400,
                )
        if int(approved.get("records_matched") or 0) < 1:
            return jsonify(message="Preview found no matching rows; nothing to apply."), 400

    field_names = resolve_bulk_update_fields(column, language, part)
    my_collection = my_client["DynamicListings"]["dl_veto_data_collection"]
    records = list(my_collection.find({"listing_id": listing_id}))

    def do_update(filter_doc, set_fields):
        oid = filter_doc["_id"]
        my_collection.update_one({"_id": oid}, {"$set": set_fields})

    result = bulk_update_listing(
        records,
        field_names=field_names,
        find=find_value,
        replace=replace_value,
        apply=not dry_run,
        update_one=do_update if not dry_run else None,
    )

    if result.get("error"):
        return jsonify(message=result["error"], **result), 400

    action = "Preview" if dry_run else "Bulk update"
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        (
            f"Veto {action} find/replace on {listing_id} column={column} lang={language}: "
            f"matched={result['records_matched']} fields={result['fields_updated']}"
        ),
    )

    truncated = ""
    if result.get("preview_truncated"):
        truncated = " Preview list truncated to 200 rows."
    skip_note = ""
    if result.get("skipped"):
        skip_note = f" Skipped {len(result['skipped'])} row(s) (see skipped list)."
    message = (
        f"{action}: scanned {result['records_scanned']} row(s), "
        f"{result['records_matched']} would change ({result['fields_updated']} field value(s))."
        f"{skip_note}{truncated}"
    )
    if not dry_run:
        message = (
            f"Updated {result['records_updated']} row(s) "
            f"({result['fields_updated']} field value(s)) in {listing_id}."
            f"{skip_note}"
        )
        session.pop(_VETO_BULK_PREVIEW_SESSION_KEY, None)
    else:
        session[_VETO_BULK_PREVIEW_SESSION_KEY] = {
            **params,
            "records_matched": result["records_matched"],
        }

    return jsonify(message=message, **result)


_VETO_DATE_PAD_PREVIEW_SESSION_KEY = "veto_date_pad_preview_approved"


@main.route("/fix_veto_dates", methods=["POST"])
def fix_veto_dates():
    if not session or not session.get("username"):
        return jsonify(message="Sign in required."), 401

    listing_id = (request.form.get("listing_id") or VETO_DEFAULT_LISTING_ID).strip()
    language = (request.form.get("language") or "en").strip().lower()
    dry_run = request.form.get("dry_run") in ("1", "true", "on", "yes")
    field_name = veto_date_field_name(language)
    if not field_name:
        return jsonify(message="Unsupported language."), 400

    params = {"listing_id": listing_id, "language": language, "action": "fix_date_pad"}

    if not dry_run:
        approved = session.get(_VETO_DATE_PAD_PREVIEW_SESSION_KEY)
        if not approved:
            return (
                jsonify(
                    message="Run Preview date fixes before applying.",
                    preview_required=True,
                ),
                400,
            )
        for key in ("listing_id", "language", "action"):
            if approved.get(key) != params.get(key):
                return (
                    jsonify(
                        message="Preview is out of date. Run Preview date fixes again, then apply.",
                        preview_stale=True,
                    ),
                    400,
                )
        if int(approved.get("records_matched") or 0) < 1:
            return jsonify(message="Preview found no dates to fix; nothing to apply."), 400

    my_collection = my_client["DynamicListings"]["dl_veto_data_collection"]
    records = list(my_collection.find({"listing_id": listing_id}))

    def do_update(filter_doc, set_fields):
        my_collection.update_one({"_id": filter_doc["_id"]}, {"$set": set_fields})

    result = fix_veto_listing_dates(
        records,
        field_name=field_name,
        apply=not dry_run,
        update_one=do_update if not dry_run else None,
    )

    action = "Preview date fix" if dry_run else "Date fix"
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        (
            f"Veto {action} on {listing_id} field={field_name}: "
            f"matched={result['records_matched']}"
        ),
    )

    truncated = " Preview list truncated to 200 rows." if result.get("preview_truncated") else ""
    if dry_run:
        message = (
            f"{action}: scanned {result['records_scanned']} row(s), "
            f"{result['records_matched']} date value(s) would be zero-padded."
            f"{truncated}"
        )
        session[_VETO_DATE_PAD_PREVIEW_SESSION_KEY] = {
            **params,
            "records_matched": result["records_matched"],
        }
    else:
        message = (
            f"Updated {result['records_updated']} row(s) in {listing_id} "
            f"({field_name}: day padded to two digits)."
        )
        session.pop(_VETO_DATE_PAD_PREVIEW_SESSION_KEY, None)

    return jsonify(message=message, **result)


def _listing_bulk_params_from_form():
    return {
        "listing_id": (request.form.get("listing_id") or "").strip(),
        "column": (request.form.get("column") or "").strip(),
        "language": (request.form.get("language") or "en").strip().lower(),
        "part": (request.form.get("part") or "all").strip().lower(),
        "find": request.form.get("find") or "",
        "replace": request.form.get("replace") or "",
    }


def _listing_date_pad_params_from_form():
    return {
        "listing_id": (request.form.get("listing_id") or "").strip(),
        "language": (request.form.get("language") or "en").strip().lower(),
        "action": "fix_date_pad",
    }


def _run_listing_bulk_update(
    *,
    collection_name: str,
    preview_session_key: str,
    resolve_fields,
    record_label,
    log_label: str,
):
    if not session or not session.get("username"):
        return jsonify(message="Sign in required."), 401

    params = _listing_bulk_params_from_form()
    listing_id = params["listing_id"]
    if not listing_id:
        return jsonify(message="Listing id is required."), 400

    dry_run = request.form.get("dry_run") in ("1", "true", "on", "yes")

    if not dry_run:
        approved = session.get(preview_session_key)
        if not approved:
            return jsonify(message="Run Preview matches before applying updates.", preview_required=True), 400
        for key in ("listing_id", "column", "language", "part", "find", "replace"):
            if approved.get(key) != params.get(key):
                return (
                    jsonify(message="Preview is out of date. Run Preview matches again.", preview_stale=True),
                    400,
                )
        if int(approved.get("records_matched") or 0) < 1:
            return jsonify(message="Preview found no matching rows; nothing to apply."), 400

    field_paths = resolve_fields(params["column"], params["language"], params["part"])
    my_collection = my_client["DynamicListings"][collection_name]
    records = list(my_collection.find({"listing_id": listing_id}))

    def do_update(filter_doc, set_fields):
        my_collection.update_one({"_id": filter_doc["_id"]}, {"$set": set_fields})

    result = bulk_update_records(
        records,
        field_paths=field_paths,
        find=params["find"],
        replace=params["replace"],
        apply=not dry_run,
        update_one=do_update if not dry_run else None,
        record_label=record_label,
    )

    if result.get("error"):
        return jsonify(message=result["error"], **result), 400

    action = "Preview" if dry_run else "Bulk update"
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        (
            f"{log_label} {action} on {listing_id} column={params['column']} lang={params['language']}: "
            f"matched={result['records_matched']}"
        ),
    )

    truncated = " Preview list truncated to 200 rows." if result.get("preview_truncated") else ""
    if dry_run:
        message = (
            f"{action}: scanned {result['records_scanned']} row(s), "
            f"{result['records_matched']} would change ({result['fields_updated']} field value(s))."
            f"{truncated}"
        )
        session[preview_session_key] = {**params, "records_matched": result["records_matched"]}
    else:
        message = (
            f"Updated {result['records_updated']} row(s) in {listing_id} "
            f"({result['fields_updated']} field value(s))."
        )
        session.pop(preview_session_key, None)

    return jsonify(message=message, **result)


def _run_listing_date_pad(
    *,
    collection_name: str,
    preview_session_key: str,
    field_paths_fn,
    record_label,
    log_label: str,
    module: str,
):
    if not session or not session.get("username"):
        return jsonify(message="Sign in required."), 401

    params = _listing_date_pad_params_from_form()
    params["module"] = module
    listing_id = params["listing_id"]
    if not listing_id:
        return jsonify(message="Listing id is required."), 400

    language = params["language"]
    dry_run = request.form.get("dry_run") in ("1", "true", "on", "yes")
    field_paths = field_paths_fn(language)
    if not field_paths:
        return jsonify(message="Unsupported language."), 400

    if not dry_run:
        approved = session.get(preview_session_key)
        if not approved:
            return jsonify(message="Run Preview date fixes before applying.", preview_required=True), 400
        for key in ("listing_id", "language", "action", "module"):
            if approved.get(key) != params.get(key):
                return jsonify(message="Preview is out of date. Run preview again.", preview_stale=True), 400
        if int(approved.get("records_matched") or 0) < 1:
            return jsonify(message="Preview found no dates to fix; nothing to apply."), 400

    my_collection = my_client["DynamicListings"][collection_name]
    records = list(my_collection.find({"listing_id": listing_id}))

    def do_update(filter_doc, set_fields):
        my_collection.update_one({"_id": filter_doc["_id"]}, {"$set": set_fields})

    result = fix_date_fields_on_records(
        records,
        field_paths=field_paths,
        apply=not dry_run,
        update_one=do_update if not dry_run else None,
        record_label=record_label,
    )

    action = "Preview date fix" if dry_run else "Date fix"
    add_log(
        datetime.datetime.now(tz=datetime.timezone.utc),
        session.get("username", "unknown"),
        f"{log_label} {action} on {listing_id}: matched={result['records_matched']}",
    )

    truncated = " Preview list truncated to 200 rows." if result.get("preview_truncated") else ""
    if dry_run:
        message = (
            f"{action}: scanned {result['records_scanned']} row(s), "
            f"{result['records_matched']} date value(s) would be zero-padded.{truncated}"
        )
        session[preview_session_key] = {**params, "records_matched": result["records_matched"]}
    else:
        message = (
            f"Updated {result['records_updated']} row(s) in {listing_id} "
            f"({result['fields_updated']} date field value(s))."
        )
        session.pop(preview_session_key, None)

    return jsonify(message=message, **result)


_GA_BULK_PREVIEW_SESSION_KEY = "ga_bulk_preview_approved"
_GA_DATE_PAD_PREVIEW_SESSION_KEY = "ga_date_pad_preview_approved"
_SC_BULK_PREVIEW_SESSION_KEY = "sc_bulk_preview_approved"
_SC_DATE_PAD_PREVIEW_SESSION_KEY = "sc_date_pad_preview_approved"


@main.route("/bulk_update_ga", methods=["POST"])
def bulk_update_ga():
    return _run_listing_bulk_update(
        collection_name="dl_ga_res_data_collection",
        preview_session_key=_GA_BULK_PREVIEW_SESSION_KEY,
        resolve_fields=resolve_ga_bulk_fields,
        record_label=ga_record_label,
        log_label="GA",
    )


@main.route("/fix_ga_dates", methods=["POST"])
def fix_ga_dates():
    return _run_listing_date_pad(
        collection_name="dl_ga_res_data_collection",
        preview_session_key=_GA_DATE_PAD_PREVIEW_SESSION_KEY,
        field_paths_fn=ga_date_pad_field_paths,
        record_label=ga_record_label,
        log_label="GA",
        module="ga",
    )


@main.route("/bulk_update_sc", methods=["POST"])
def bulk_update_sc():
    return _run_listing_bulk_update(
        collection_name="dl_cd_data_collection",
        preview_session_key=_SC_BULK_PREVIEW_SESSION_KEY,
        resolve_fields=resolve_sc_bulk_fields,
        record_label=sc_record_label,
        log_label="SC",
    )


@main.route("/fix_sc_dates", methods=["POST"])
def fix_sc_dates():
    return _run_listing_date_pad(
        collection_name="dl_cd_data_collection",
        preview_session_key=_SC_DATE_PAD_PREVIEW_SESSION_KEY,
        field_paths_fn=sc_date_pad_field_paths,
        record_label=sc_record_label,
        log_label="SC",
        module="sc",
    )
