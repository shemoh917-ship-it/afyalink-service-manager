from pathlib import Path
import re

path = Path("app/__init__.py")
source = path.read_text(encoding="utf-8-sig")

marker = "# AFYALINK AUTOMATIC BLUEPRINT CONNECTION"

if marker not in source:
    block = '''
    # AFYALINK AUTOMATIC BLUEPRINT CONNECTION
    from pathlib import Path as _Path
    import importlib as _importlib
    from flask import Blueprint as _Blueprint

    _routes_folder = _Path(__file__).parent / "routes"

    for _route_file in _routes_folder.glob("*.py"):
        if _route_file.stem.startswith("_"):
            continue

        try:
            _module = _importlib.import_module(
                "app.routes." + _route_file.stem
            )

            for _object in vars(_module).values():
                if isinstance(_object, _Blueprint):
                    if _object.name in ("reports", "case_management"):
                        if _object.name not in app.blueprints:
                            app.register_blueprint(_object)
                            print("CONNECTED:", _object.name)

        except Exception as _error:
            print("ROUTE MODULE ERROR:", _route_file.name, _error)
'''

    match = re.search(r"(?m)^(\s*)return app\s*$", source)

    if not match:
        raise RuntimeError("Could not locate return app in app/__init__.py")

    source = source[:match.start()] + block + "\n" + source[match.start():]
    path.write_text(source, encoding="utf-8")

print("Blueprint connection code installed.")
