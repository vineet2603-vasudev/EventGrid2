import os
import sys
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.template.loader import get_template
from django.template import Template, TemplateSyntaxError
from django.urls import reverse, NoReverseMatch

def audit_all_templates():
    print("=" * 80)
    print("CHECKING ALL TEMPLATES FOR SYNTAX ERRORS AND BROKEN URL TAGS")
    print("=" * 80)

    templates_dir = os.path.join(BASE_DIR, 'templates')
    all_templates = []
    for root, dirs, files in os.walk(templates_dir):
        for file in files:
            if file.endswith('.html'):
                rel_path = os.path.relpath(os.path.join(root, file), templates_dir)
                all_templates.append(rel_path.replace('\\', '/'))

    print(f"Discovered {len(all_templates)} templates.")

    syntax_errors = []
    url_tag_errors = []

    # Regex to find {% url 'name' ... %} or {% url "name" ... %}
    url_pattern = re.compile(r"""\{%\s*url\s+['"]([^'"]+)['"]([^%]*)%\}""")

    for tmpl_name in all_templates:
        tmpl_path = os.path.join(templates_dir, tmpl_name)
        with open(tmpl_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 1. Syntax check
        try:
            get_template(tmpl_name)
        except Exception as e:
            syntax_errors.append((tmpl_name, str(e)))
            print(f"  [SYNTAX ERROR] {tmpl_name}: {e}")
            continue

        # 2. Check URL tag names
        matches = url_pattern.findall(content)
        for view_name, args_str in matches:
            # Check if view_name exists in reverse mapping
            try:
                # Try simple reverse without args
                reverse(view_name)
            except NoReverseMatch as e:
                # If it requires arguments, that's expected to fail reverse() without args,
                # but if the name doesn't exist AT ALL, the error says:
                # "Reverse for '...' not found. '...' is not a valid view function or pattern name."
                err_msg = str(e)
                if "is not a valid view function or pattern name" in err_msg:
                    url_tag_errors.append((tmpl_name, view_name, err_msg))
                    print(f"  [BROKEN URL NAME] {tmpl_name} references '{view_name}' which does NOT exist!")
            except Exception:
                pass

    print("\n" + "=" * 80)
    print(f"TEMPLATE AUDIT COMPLETE: {len(syntax_errors)} Syntax Errors, {len(url_tag_errors)} Broken URL Tags")
    print("=" * 80)

    if syntax_errors:
        print("\nSyntax Errors:")
        for t, err in syntax_errors:
            print(f"  - {t}: {err}")

    if url_tag_errors:
        print("\nBroken URL Tags:")
        for t, u, err in url_tag_errors:
            print(f"  - {t}: url '{u}' -> {err}")

if __name__ == '__main__':
    audit_all_templates()
