"""Release regression guards for detached background workers and recent coverage."""
import ast
import unittest
from release_check import ROOT, FOUNDATION, available_modules
from rc_runtime import test_command, frozen
from branding import CURRENT_GAME
from workflows import PROJECT_SUBTITLE

class AuditGuards(unittest.TestCase):
    def test_asset_workers_do_not_capture_tk_editor(self):
        if frozen():
            from app import App
            import dis
            import types
            for method,name in [('start_master_load','job'),('land_for','work'),('mesh_for','work')]:
                def codes(code):
                    yield code
                    for item in code.co_consts:
                        if isinstance(item,types.CodeType):yield from codes(item)
                fn=getattr(App,method)
                import inspect
                worker=next(c for c in codes(inspect.unwrap(fn).__code__) if c.co_name==name)
                self.assertNotIn('self',worker.co_freevars);self.assertIn('events',worker.co_freevars)
            return
        tree=ast.parse((ROOT/'app.py').read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='App')
        for method,name in [('start_master_load','job'),('land_for','work'),('mesh_for','work')]:
            outer=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==method)
            worker=next(n for n in ast.walk(outer) if isinstance(n,ast.FunctionDef) and n.name==name)
            self.assertFalse(any(isinstance(n,ast.Name) and n.id=='self' for n in ast.walk(worker)),method)
            self.assertTrue(any(isinstance(n,ast.Name) and n.id=='events' for n in ast.walk(worker)),method)
    def test_foundation_includes_recent_release_fixes(self):
        required={'test_home_wizard_polish','test_preview17_nav','test_project_delete_preview18','test_interior_floor_coverage','test_preview13_ui','test_portable_content_preview11','test_preview10_performance','test_release_audit_preview19'}
        self.assertTrue(required.issubset(FOUNDATION))
        self.assertTrue(set(FOUNDATION).issubset(available_modules()))
    def test_canonical_brand_and_crash_diagnostics(self):
        self.assertIn(CURRENT_GAME.label,PROJECT_SUBTITLE)
        if not frozen():self.assertIn('faulthandler',test_command('test_core'))
