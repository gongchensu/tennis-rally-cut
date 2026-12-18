"""Install the bundled skill locally. No video files are read or uploaded."""
import argparse,datetime,os,shutil,subprocess,sys,venv
from pathlib import Path
NAME='tennis-rally-cut'
src=Path(__file__).resolve().parent/NAME
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',type=Path,default=Path.home()/'.agents'/'skills',help='Parent directory for skills')
p.add_argument('--upgrade',action='store_true',help='Back up and replace an existing installation in this root')
p.add_argument('--offline',type=Path,help='Local directory of compatible wheels for pip')
args=p.parse_args()
if sys.version_info<(3,10):sys.exit('Use Python 3.10 or later. Tested with 3.12.')
root=args.root.expanduser().resolve()
dest=root/NAME
if dest.is_symlink():sys.exit('Existing symlink, update the original folder separately.')
if dest.exists() and (not args.upgrade or not (dest/'SKILL.md').is_file()):
    sys.exit(f'Already exists: {dest}. Review the existing skill first. Use --upgrade to back up and replace it.')
if src.resolve()==dest.resolve():sys.exit('Run the installer in a separate extraction folder.')
if root==Path.home()/'.agents'/'skills':
    legacy=Path(os.getenv('CODEX_HOME',Path.home()/'.codex'))/'skills'/NAME
    if (legacy/'SKILL.md').exists() and legacy.resolve()!=dest.resolve():
        sys.exit(f'Found another installation at {legacy}. To update it use --root "{legacy.parent}" --upgrade after review.')
if not (src/'SKILL.md').is_file():sys.exit('Extract the complete ZIP before installing.')
if any(path.is_symlink() for path in src.rglob('*')):sys.exit('Unexpected symlink inside source')
root.mkdir(parents=True,exist_ok=True)
backup=None
if dest.exists():
    backup=root.parent/'skill-backups'/(NAME+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.parent.mkdir(exist_ok=True,parents=True)
    dest.rename(backup)
    print('Previous version saved at',backup)
env=os.environ.copy()
for key in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','FF'):env.pop(key,None)
env['PYTHONNOUSERSITE']='1'
try:
    shutil.copytree(src,dest,ignore=shutil.ignore_patterns('.venv','__pycache__','*.pyc','.DS_Store'))
    v=dest/'.venv'
    venv.EnvBuilder(with_pip=True).create(v)
    py=v/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    cmd=[str(py),'-m','pip','--disable-pip-version-check','install','--only-binary=:all:']
    if args.offline:cmd+=['--no-index','--find-links',str(args.offline.resolve())]
    subprocess.run(cmd+['-r',str(dest/'requirements.txt')],env=env,check=True)
    subprocess.run([str(py),str(dest/'scripts/run.py'),'doctor'],env=env,check=True)
except BaseException:
    if dest.exists():shutil.rmtree(dest)
    if backup:backup.rename(dest)
    raise
print('Installed',dest)
