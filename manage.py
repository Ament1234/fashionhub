#!/usr/bin/env python
import os
import sys

def find_settings_module():
    """
    Try to detect the Django project package (the folder that contains settings.py).
    We assume manage.py sits in project root.
    If found, return '<pkg>.settings'. Otherwise return fallback 'yourapp.settings'.
    """
    cwd = os.path.abspath(os.path.dirname(__file__))
    # look in immediate subdirectories for settings.py
    for name in os.listdir(cwd):
        path = os.path.join(cwd, name)
        if os.path.isdir(path):
            settings_path = os.path.join(path, 'settings.py')
            if os.path.isfile(settings_path):
                return f"{name}.settings"
    # fallback: maybe settings.py is at root
    if os.path.isfile(os.path.join(cwd, 'settings.py')):
        # If settings.py is at root, use plain 'settings'
        return "settings"
    # final fallback: keep the original placeholder
    return "yourapp.settings"

def main():
    """Run administrative tasks."""
    settings_module = find_settings_module()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', settings_module)
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()
