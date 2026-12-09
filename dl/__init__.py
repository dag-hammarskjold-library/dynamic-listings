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
    app.config["SESSION_PERMANENT"] = False

    # Filesystem sessions break on Lambda/Zappa (next request may hit another instance).
    on_lambda = bool(os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
    if on_lambda:
        app.config["SESSION_COOKIE_HTTPONLY"] = True
        app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
        app.config["SESSION_COOKIE_SECURE"] = True
    else:
        app.config["SESSION_TYPE"] = "filesystem"
        Session(app)

    @app.context_processor
    def inject_template_globals():
        return {"version": os.getenv("ACTUAL_VERSION", "1")}

    return app