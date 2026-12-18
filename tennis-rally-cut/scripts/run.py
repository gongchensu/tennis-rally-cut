"""Cross-platform entry point using the installed skill's isolated environment."""
from pathlib import Path
import os,sys,subprocess,tempfile
here=Path(__file__).resolve().parent
root=here.parent
env=root/'.venv'
python=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
commands=('analyze','starts','ends','lobs','stutter','render')
def doctor():
    import cv2,numpy as np,engine
    print('Python',sys.version.split()[0],'OpenCV',cv2.__version__,'NumPy',np.__version__,flush=True)
    ff=os.environ['FF']
    for model in ('serve','live'):
        x=engine.features(np.zeros((80,27)),np.zeros(80),model)
        y=engine.predict(x,model)
        if len(y)!=80 or not np.isfinite(y).all(): raise ValueError('Model failed: '+model)
    with tempfile.TemporaryDirectory() as d:
        file=str(Path(d)/'sample.mp4')
        cmd=[ff,'-v','error','-nostdin','-f','lavfi','-i','testsrc2=size=320x180:rate=30:duration=1','-f','lavfi','-i','sine=duration=1','-c:v','libx264','-c:a','aac',file]
        subprocess.run(cmd,check=True)
        subprocess.run([ff,'-v','error','-xerror','-i',file,'-f','null','-'],check=True)
    subprocess.run([sys.executable,'-m','unittest','discover','-s',str(here),'-p','test_*.py'],check=True)
    print('PASS: models, video/audio encode and decode, editing regression tests')
def main():
    if len(sys.argv)<2 or sys.argv[1] not in (*commands,'doctor'):
        sys.exit('Use doctor or '+', '.join(commands))
    clean=os.environ.copy()
    for key in ('PYTHONHOME','PYTHONPATH'):clean.pop(key,None)
    clean['PYTHONNOUSERSITE']='1'
    if python.is_file() and Path(sys.prefix).resolve()!=env.resolve():
        return subprocess.call([str(python),str(Path(__file__).resolve()),*sys.argv[1:]],env=clean)
    if not os.environ.get('FF'):
        import imageio_ffmpeg
        os.environ['FF']=imageio_ffmpeg.get_ffmpeg_exe()
    if sys.argv[1]=='doctor':
        doctor()
        return 0
    clean['FF']=os.environ['FF']
    return subprocess.call([sys.executable,str(here/(sys.argv[1]+'.py')),*sys.argv[2:]],env=clean)
if __name__=='__main__':sys.exit(main())
