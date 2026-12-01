import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from django.contrib import admin

def test_admin_changelists():
    print("=" * 80)
    print("TESTING DJANGO ADMIN SITES & CHANGELISTS")
    print("=" * 80)

    admin_user = User.objects.get(username='admin')
    client = Client()
    client.force_login(admin_user)

    admin_errors = []
    # Test all registered models in admin
    for model, model_admin in admin.site._registry.items():
        app_label = model._meta.app_label
        model_name = model._meta.model_name
        changelist_url = f"/admin/{app_label}/{model_name}/"
        add_url = f"/admin/{app_label}/{model_name}/add/"

        # Test changelist
        try:
            resp = client.get(changelist_url)
            if resp.status_code != 200:
                print(f"  [ERROR] {changelist_url} returned {resp.status_code}")
                admin_errors.append((changelist_url, resp.status_code))
            else:
                print(f"  [OK] {changelist_url} (200)")
        except Exception as e:
            print(f"  [EXCEPTION] {changelist_url}: {e}")
            admin_errors.append((changelist_url, str(e)))

        # Test add page GET
        try:
            resp = client.get(add_url)
            if resp.status_code != 200:
                print(f"  [ERROR ADD] {add_url} returned {resp.status_code}")
                admin_errors.append((add_url, resp.status_code))
        except Exception as e:
            print(f"  [EXCEPTION ADD] {add_url}: {e}")
            admin_errors.append((add_url, str(e)))

    print("\n" + "=" * 80)
    print(f"ADMIN TEST COMPLETE: {len(admin_errors)} errors encountered.")
    print("=" * 80)

if __name__ == '__main__':
    test_admin_changelists()
