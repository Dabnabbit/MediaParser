"""Flask application factory module.

Provides create_app() factory function following Flask best practices.
Creates and configures the application with database and storage setup.
"""
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text


class Base(DeclarativeBase):
    """Base class for SQLAlchemy models."""
    pass


# Initialize SQLAlchemy with custom base
db = SQLAlchemy(model_class=Base)


def ensure_directories(app):
    """Create storage directories if they don't exist.

    Args:
        app: Flask application instance with config loaded
    """
    for folder_key in ['UPLOAD_FOLDER', 'PROCESSING_FOLDER', 'OUTPUT_FOLDER']:
        path = app.config[folder_key]
        path.mkdir(parents=True, exist_ok=True)

    # Also ensure instance directory exists
    instance_path = app.config.get('INSTANCE_DIR')
    if instance_path:
        instance_path.mkdir(parents=True, exist_ok=True)


def create_app(config_name='development', config_overrides=None):
    """Application factory function.

    Args:
        config_name: Configuration environment ('development' or 'production')
        config_overrides: Optional dict applied on top of the config class before
            the database is initialised. Tests use this to point the app at a
            temporary database and storage tree; setting these keys after
            create_app() returns has no effect on the already-bound engine.

    Returns:
        Configured Flask application instance
    """
    # Create Flask application
    app = Flask(__name__, instance_relative_config=True)

    # Load configuration
    from config import config as config_dict, INSTANCE_DIR
    app.config.from_object(config_dict[config_name])
    app.config['INSTANCE_DIR'] = INSTANCE_DIR
    if config_overrides:
        app.config.update(config_overrides)

    # Validate timezone configuration
    config_dict[config_name].validate_timezone()

    # Initialize database
    db.init_app(app)

    # Ensure storage directories exist and setup database
    with app.app_context():
        ensure_directories(app)

        # Also ensure thumbnails directory exists
        thumbnails_dir = app.config.get('UPLOAD_FOLDER').parent / 'thumbnails'
        thumbnails_dir.mkdir(parents=True, exist_ok=True)
        app.config['THUMBNAILS_FOLDER'] = thumbnails_dir

        # Import models to register them with SQLAlchemy
        from app import models  # noqa: F401 - registers models

        # Enable SQLite WAL mode for better concurrency
        if 'sqlite' in app.config.get('SQLALCHEMY_DATABASE_URI', ''):
            with db.engine.connect() as conn:
                conn.execute(text('PRAGMA journal_mode=WAL'))
                conn.execute(text('PRAGMA busy_timeout=5000'))
                conn.commit()

        # Create all tables
        db.create_all()

    # Register blueprints
    from app.routes import upload_bp, jobs_bp, api_bp, settings_bp, review_bp
    app.register_blueprint(upload_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(review_bp)

    # Main route
    @app.route('/')
    def index():
        from flask import render_template
        from app.models import Job, JobStatus

        # Get current job if exists (for session resume)
        current_job = Job.query.filter(
            Job.status.in_([JobStatus.RUNNING, JobStatus.PAUSED, JobStatus.PENDING])
        ).order_by(Job.created_at.desc()).first()

        return render_template('index.html', current_job=current_job)

    # Serve thumbnails from storage directory
    @app.route('/thumbnails/<path:filename>')
    def serve_thumbnail(filename):
        from flask import send_from_directory
        resp = send_from_directory(app.config['THUMBNAILS_FOLDER'], filename)
        resp.cache_control.no_cache = True
        return resp

    # Serve full images from uploads directory
    @app.route('/uploads/<path:filename>')
    def serve_upload(filename):
        from flask import send_from_directory
        resp = send_from_directory(app.config['UPLOAD_FOLDER'], filename)
        resp.cache_control.no_cache = True
        return resp

    return app
