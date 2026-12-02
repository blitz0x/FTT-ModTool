"""Home commands for safe project and recovery copies."""
from pathlib import Path
from dark_dialogs import filedialog, messagebox
from background_publish import run_job, PublishCancelled
from ftt.projects.project_checkpoint import checkpoint
from session import stamp


def create_checkpoint(app, recovery=False):
    if getattr(app, '_publish_busy', False): return
    if recovery:
        # Finish outstanding writes; do not autosave over the recovery we want to rescue.
        app._finish_narrative_autosave(wait=True)
        current = Path(app.session_path)
        chosen = filedialog.askopenfilename(parent=app, title='Choose current, previous or archived recovery session', initialdir=str(current.parent), initialfile=current.name, filetypes=[('Recovery sessions','*.ftt *.json'),('All files','*')])
        if not chosen: return
        source = Path(chosen)
        expected = stamp(source)
        if expected is None:
            messagebox.showinfo('Recovery copy', 'The selected recovery session is missing.', parent=app)
            return
    else:
        if not app.publish_ready() or not app.save(): return
        source, expected = Path(app.project), app.project_stamp
    name = (source.stem + '-checkpoint.ftt') if not recovery else 'Recovered-project.ftt'
    p = filedialog.asksaveasfilename(parent=app, title='Save independent recovery copy' if recovery else 'Save named project checkpoint', initialfile=name, initialdir=str(source.parent), defaultextension='.ftt', filetypes=[('FTT project','*.ftt')])
    if not p: return
    try:
        result = run_job(app, app, 'Verifying recovery copy…' if recovery else 'Creating project checkpoint…', lambda control: checkpoint(source,p,expected=expected,recovery=recovery,control=control))
    except PublishCancelled: return
    except Exception as exc:
        messagebox.showerror('Copy not created', str(exc), parent=app); return
    app.status.set(f'Verified project copy: {result}')
    messagebox.showinfo('Verified project copy', f'Created an independent project:\n{result}\n\nYour current project was not replaced. Open the copy using Open project to continue from it.', parent=app)
