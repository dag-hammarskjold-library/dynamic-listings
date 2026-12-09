# imports modules

from flask import Flask
from dotenv import dotenv_values, load_dotenv
from flask_session import Session
import os

load_dotenv()

from .routes import main

# creation of the app factory function

def create_app(test_config=None):
    app=Flask(__name__) 

    app.register_blueprint(main)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_PERMANENT"] = False
    Session(app)

    @app.context_processor
    def inject_template_globals():
        return {"version": os.getenv("ACTUAL_VERSION", "1")}

    return app