import os
import logging
from flask import Flask
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from security import validate_jwt_config

# Establish basic logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def create_app():
    # Initialize Flask App
    app = Flask(__name__)
    app.config.from_object(Config)
    validate_jwt_config(app.config)
    proxies = int(app.config.get("TRUSTED_PROXY_COUNT", 0))
    if proxies > 0:
        # The client IP (used by the sign-in limits) comes from X-Forwarded-For,
        # trusting only the hops our own hosting adds.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies)
    CORS(
        app,
        resources={r"/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=False,
        max_age=86400,
    )

    # Register blueprints
    from routes.auth import auth_bp, init_oauth
    from routes.uploads import uploads_bp
    from routes.maintenance import maintenance_bp
    from routes.chatbot import chatbot_bp
    from routes.idea_search import idea_search_bp
    from routes.profile import profile_bp
    from routes.interactions import interactions_bp
    from routes.usage import usage_bp
    from routes.progress import progress_bp
    from routes.outfits import outfits_bp
    from routes.recreate import recreate_bp
    from rate_limit import refund_on_server_error


    app.register_blueprint(auth_bp)
    init_oauth(app)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(idea_search_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(interactions_bp)
    app.register_blueprint(usage_bp)
    app.register_blueprint(progress_bp)
    app.register_blueprint(outfits_bp)
    app.register_blueprint(recreate_bp)
    app.after_request(refund_on_server_error)


    return app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=Config.DEBUG)
