import os
from pathlib import Path
from dotenv import load_dotenv 

BASE_DIR = Path(__file__).resolve().parent.parent
# Load environment variables from .env file
load_dotenv(BASE_DIR / ".env")

# ----- BASE DIR -----
BASE_DIR = Path(__file__).resolve().parent.parent

# ----- BASIC DJANGO SETTINGS -----
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-d9g3%9z$w$+fp_eh7ud)b7osenwg*sz=+@1d4npv!b=@xay9ni-change-in-render!')

DEBUG = False

ALLOWED_HOSTS = ["*"]


# ----- APPS -----
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'whitenoise.runserver_nostatic',
    'yourapp',  # your app
]


# ----- MIDDLEWARE -----
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',          # added
    'django.contrib.auth.middleware.AuthenticationMiddleware',  # added
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',  # added
]


# ----- URLS / WSGI -----
# ✅ IMPORTANT: keep this as yourapp.urls (NOT project.urls)
ROOT_URLCONF = 'yourapp.urls'

WSGI_APPLICATION = 'yourapp.wsgi.application'


# ----- TEMPLATES -----
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates', BASE_DIR / 'yourapp' / 'templates'],  # home.html, man.html, etc.
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.template.context_processors.static',
                'django.template.context_processors.media',
                'django.contrib.auth.context_processors.auth',       # added
                'django.contrib.messages.context_processors.messages' # added
            ],
        },
    },
]


# ----- DATABASE -----
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# ----- INTERNATIONALIZATION (optional but good to have) -----
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# ----- STATIC FILES -----
STATIC_URL = '/static/'

STATICFILES_DIRS = [
    BASE_DIR / "yourapp" / "static",  # e:\main project\yourapp\static
]

STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')


# ----- MEDIA (user uploaded photos + dataset images) -----
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'


# ----- DEFAULT AUTO FIELD -----
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# redirect for login_required / user_passes_test
LOGIN_URL = '/admin/login/'

# Gemini API Key from .env
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

