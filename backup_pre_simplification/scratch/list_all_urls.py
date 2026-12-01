import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.urls import get_resolver

def print_urls(patterns, prefix=''):
    for p in patterns:
        if hasattr(p, 'url_patterns'):
            namespace = getattr(p, 'namespace', '')
            print_urls(p.url_patterns, prefix + str(p.pattern))
        else:
            name = getattr(p, 'name', '')
            print(f"/{prefix}{p.pattern}  -->  name='{name}'")

print_urls(get_resolver().url_patterns)
