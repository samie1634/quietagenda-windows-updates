"""QuietAgenda Windows widget. Uses only Python standard library."""
import calendar
import datetime as dt
import hashlib
import queue
import threading
import urllib.request
import json, os, shutil, subprocess, sys, tempfile, re, time, uuid
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
import tkinter.font as tkfont

def state_dir():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'QuietAgenda-PC'
STATE=state_dir()
PREF=STATE/'widget-settings.json'
FEED=STATE/'widget-feed.json'
QUEUE=STATE/'widget-queue'
OP_ID=re.compile(r'^\d{19}-[a-f0-9]{32}$')
EVENT_ID=re.compile(r'^[A-Za-z0-9-]{1,100}$')
WIDGET_VERSION=(1,0,8)
CHECK_SECONDS=3600
UPDATE_READY="업데이트 준비됨 · 자동 재실행 대기"
UPDATE_REPO='samie1634/quietagenda-windows-updates'
UPDATE_ROOT='https://raw.githubusercontent.com/'+UPDATE_REPO+'/'
# Only enable after the dedicated release repository and its first manifest are verified.
UPDATE_CHANNEL_READY=True
TIME=re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')

def write_op(kind,**fields):
    opid=f'{time.time_ns():019d}-{uuid.uuid4().hex}'
    atomic_json(QUEUE/(opid+'.json'),dict(opId=opid,kind=kind,**fields))

def queued_ops():
    out=[]
    for p in sorted(QUEUE.glob('*.json')):
        if not OP_ID.fullmatch(p.stem):continue
        x=read_json(p)
        if isinstance(x,dict) and x.get('opId')==p.stem:out.append(x)
    return out

def overlay(entries,ops):
    result=[dict(x) for x in entries if isinstance(x,dict)]
    keyed={x['id']:x for x in result if x.get('id')}
    for o in ops:
        if o.get('kind')=='add' and isinstance(o.get('event'),dict):
            x=o['event']; k=x.get('id')
            if k and k not in keyed:
                copy=dict(x);result.append(copy);keyed[k]=copy
        elif o.get('kind')=='status' and o.get('eventId') in keyed and isinstance(o.get('confirmed'),bool):
            keyed[o['eventId']]['confirmed']=o['confirmed']
    return result

KST=dt.timezone(dt.timedelta(hours=9))
def today(): return dt.datetime.now(KST).date().isoformat()

def display_days(data, day):
    groups={day:[]}
    for x in data:
        if not isinstance(x,dict) or x.get('cancelled'):continue
        d=x.get('date','')
        if not isinstance(d,str) or d<day:continue
        try: dt.date.fromisoformat(d)
        except ValueError:continue
        groups.setdefault(d,[]).append(x)
    return [(d,sorted(xs,key=lambda x:x.get('start') or '99:99')) for d,xs in sorted(groups.items())]

def atomic_json(path,payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    t=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            t=Path(f.name); json.dump(payload,f,ensure_ascii=False)
        t.replace(path)
    finally:
        if t and t.exists():t.unlink()

def read_json(p):
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return None

def install(root):
    if sys.platform!='win32':
        messagebox.showinfo('QuietAgenda','설치 기능은 Windows에서만 사용할 수 있습니다.',parent=root);return
    if not messagebox.askyesno('QuietAgenda 위젯 설치','이 Windows 계정에 위젯 파일과 시작 메뉴 바로가기를 추가할까요?\n자동 시작과 관리자 권한은 사용하지 않습니다.',parent=root):return
    try:
        dest=STATE/'widget'/'quietagenda-widget.py'
        dest.parent.mkdir(parents=True,exist_ok=True)
        src=Path(__file__).resolve()
        if src!=dest.resolve():shutil.copy2(src,dest)
        exe=Path(sys.executable).with_name('pythonw.exe')
        if not exe.is_file():exe=Path(sys.executable)
        env=dict(os.environ,QUIETAGENDA_WIDGET_EXE=str(exe),QUIETAGENDA_WIDGET_SOURCE=str(dest))
        script="""$d=[Environment]::GetFolderPath('Programs');
$p=Join-Path $d 'QuietAgenda Widget.lnk';
$w=New-Object -ComObject WScript.Shell;
$s=$w.CreateShortcut($p);
$s.TargetPath=$env:QUIETAGENDA_WIDGET_EXE;
$s.Arguments='"'+$env:QUIETAGENDA_WIDGET_SOURCE+'"';
$s.WorkingDirectory=Split-Path -Parent $env:QUIETAGENDA_WIDGET_SOURCE;
$s.Description='QuietAgenda horizontal calendar widget';
$s.Save();
if(-not (Test-Path -LiteralPath $p)){exit 1}"""
        res=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],env=env,capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if res.returncode:raise OSError('시작 메뉴 바로가기를 만들지 못했습니다.')
    except (OSError,subprocess.SubprocessError) as e:
        messagebox.showerror('설치 확인 필요',str(e),parent=root);return
    messagebox.showinfo('설치 완료','시작 메뉴에서 “QuietAgenda Widget”을 열면 됩니다. 같은 PC의 마지막 일정으로 표시합니다.',parent=root)

W,H = 468,208
COLS=(17,62,126,212,272)
TABLE_PT=10
SLIDER_X1,SLIDER_X2,SLIDER_Y=W-108,W-28,H-18
SKIN={'plate': 'iVBORw0KGgoAAAANSUhEUgAAAdQAAADQCAYAAAC+wZDOAAADWklEQVR42u3ZsWrDQBBFUWsKY///x9q4cSqRQAhod2dQkjmn18psc3nW5QIALNuqX/B4vt6uGYCz3W/X0ualHy6gAHQMbMphIgpA97iGmALQXUbLtjNfDgD/Za0OPySkAAjrd0N/+YopAF2MNi+qDgaATlGN7AMBoGNUI+sgAOgc1RBTAFiPaogpAKxHNVwPAKwL6xQA1leqhQoAFQvVOgWA8ZVqoQJA9kK1TgFgbqVaqACQuVCtUwCYX6kWKgBkLlQAQFAB4Pyg+n4KAHP2hlqoAJC1UAEAQQUAQQUAQQUABBUABBUABBUABBUAEFQAEFQAEFQAEFQAQFABQFABQFABQFABAEEFAEEFAEEFAEEFAAQVAAQVAAQVAAQVABBUABBUABBUABBUAEBQAUBQAUBQAQBBBQBBBQBBBQBBBQAEFQAEFQAEFQAEFQAQVAAQVAAQVAAQVABAUAFAUAFAUAFAUAEAQQUAQQUAQQUAQQUABBUABBUABBUAEFQAEFQAEFQAEFQAQFABQFABQFABQFABAEEFAEEFAEEFAEEFAAQVAAQVAAQVAAQVABBUABBUABBUABBUAEBQAUBQAUBQAUBQAQBBBQBBBQBBBQAEFQAEFQAEFQAEFQAQVAAQVAAQVAAQVABAUAFAUAFAUAFAUAEAQQUAQQUAQQUAQQUABBUABBUABBUABBUAEFQAEFQAEFQAEFQAQFABQFABQFABAEEFAEEFAEEFAEEFAAQVAAQVAAQVAAQVABBUABBUABBUABBUAEBQAUBQAUBQAUBQAQBBBQBBBQBBBQBBBQAEFQAEFQAEFQAQVAAQVAAQVAAQVABAUAFAUAFAUAFAUAEAQQUAQQUAQQUAQQUABBUABBUABBUABBUAEFQAEFQAEFQAEFQAQFABQFABQFABQFABAEEFAEEFAEEFAPag3m/XzVUAwLi9oRYqAGQtVABAUAHg9wTVd1QAGPO1nRYqAGQuVCsVAObWqYUKABUL1UoFgPF1aqECQNVCtVIBYGydWqgAULlQrVQAGGtjzD4IAGJ6MKiiCgDHWhhZBwFA15geDqqoAiCmSUEVVQDE9GfTgXw8X2/XDUD3kC4HVVgBENJPcfYPAIC/HtOUhWqxAtA1oqVBFVgAOgQUACjwAa+1hZSfC7IlAAAAAElFTkSuQmCC', 'highlight': 'iVBORw0KGgoAAAANSUhEUgAAAbgAAAAaCAYAAADFaUniAAACnklEQVR42u3dvY4cRRSG4e9UVff07Ng72jH2MiDzE5mAkMQJskEi5D5I+QlIbIFEAkQ4JCEhWcl3YGmEuAE74EeWsGSB10ZmsQS7Mz3dXXUIbBCXMLN6n0s4yauvVVKbJLl7MLPyy6O/96eT5n0L9m7X5UvuMgEAsGHc3WM0xRgOzfTdqiufX5yN7ri7mZlLkv0bt/u/r97ZmVRfN018qW2lvuu4IABggyMnpZTUjIPykJfrvnz8/G51Q1Iws2yS9Ohx//aZWbrVtlK7WmczBTNjvQEANn7JSSpmFud7tX77o/304vnx9cXCkx0e/nXedprbVYrz9bovZhY5GQBg20IXQhjGO7HqTvKbF2b196HU1Ydnz1YvtC1xAwBsJzOznEtIMWiQX/PrHuzB0fpePYqv9F12SYEzAQC2dceFkCSVpa/y6yEEe7XvshE3AMC277icB6Wqmnit14J7cY4CADhdW04lSLyWBACcPnyWBAAQOAAACBwAAAQOAAACBwAAgQMAEDgAAAgcAAAbHbhnvxoAAOA08RBjNBIHADgtzKRSrAo5l8epCs6SAwBsuxCihn5YV8l+De5+azxOJqlwGgDAtnL30jRJQ8539+/VP4do9tlqOfQpRVYcAGCbDZNGZrIv7A3rw/zc6Ich+wcXdlMyU3H3TOgAANsz3Ly4ezefjeqjJ/3N+V797WLhKR0ceHxxZjceHK2fm5wZXUtROj7OynkgcgCAjRZCsPG4tp1G9Z8nw0F/vHxPe1O/ckXZnuXPzMwfPunfqurwUSnlcghpKpfE3+IAABu3256+lsy5b4OFn3LRV/vT9M3/m/ZfvhYLT1ev2iBJS/eXlyfDpWGQ52EgcQCAjUvc7rSRih5+WevHT8yK+9OmmZlL0j9E3R3jJi7qUgAAAABJRU5ErkJggg==', 'add': 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAABsklEQVR42tWVP2sUURTFf+fNbCZrEi3CgoHVQgNCCiGmSMBiwTLazudZ8lGs01rYydooSFrBRlgimCZFSGJ2MrtzLHYMm3UjMyTFeuHB490/nHveuVyYM1N55seiGshJ0zRqtVpRv98v6rRcKaa9ky4uXp5/BPJ8pfWq33ublX7/Kzmu067hoVA7OvuVAIMqAEO1ul39+Lx/AXzDDBtJVpmiQL0WEnAtFYWaUnRdCcc3F+mG60C6wBcB5FkSxv6vgo0yfq+oqKhu6HQ6Mz9/fXP3w/rm7hD/jXSccwVK0zIVwNrWm+aS3UNatX0oO3iCFqHniPvAJ9ujMlGWCkmPsI/Ppc7Pg3cXf9iYgdS5CGu220DQ9R4DIOxtXSe1kDQyxdH0N2jqboAnW+mDxllWsDp25FkSGklW5IPR+2BvR8SPaXI6Gl4qihfMMeTLSfh+sH8yXauW5J6+eN2T/XKQLK2Uc3ErmU6cNCqpEcBicdoofWFGfFWZTtqGy3cBRPGCJ+J8d5MsMpBvO8kzKNtzeydtAs8Q8XjQqllcrwGOwIej5XvZXW+2q4Vz05T/NzZ/S/83dS6Q/3UsYl8AAAAASUVORK5CYII=', 'clock': 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAEHUlEQVR42rVVTWhcVRT+zr33zSSZFASbWFNRmZk0mkXI5CVirfACYmlmoqnF11VVBBF0qXbrEEXqwtaVFd25EnlosZKkKg0+UamWaRoXIbGTtEpbZARb25j5ee/e42JmMpPa1NTqhbs4vPPu953v/AH/86EN+gm4LjmFwqq/7w8bYNzcIn5WVO+NCLry30XguhKepwHgnqH0FovFEJj7AQFBfC4g/f3Zk1M/Xeu7MYDaD/H+TLeU4gDAe5TVQlz/iQgmDGBMeIK1fjV/eurLaqR/l4zWfTw18qwS1jvCslrDoDTNbD4B0ZxkJsPURULuJKKnSCrooHwof2ri5apcngHA68sCINE/8nTPA3u4e/Cxi0l7187652Qqczxhpz+v29vs0fuS9qh///a9nEiNHK6mbW3OGhFkswLj45y0d8dJmFkwX0Fghs7MTlwAXNnzULktLIYLQog7pVCb5++1LsPzNFxXJhdXPrOibSNBafnJ/MzUx805aaCNzxEANqbylpRWTJtw35nZiQvJ5K4oACx8d/QqCHNsOGTLVOB52raft+B5GkY/Ewal35nEu319+2LwPFMnLxqReDrZ73ZIIUeDctFfOjU1DdeV+fyxMtBLcF0JRhTg1ahzufdDx3FU/vSx37TWb1uR1o4/1aWHATBcVzQA6oYs7pBWixJCfAiA4Hn6rgfdVmA8hOdpBgUArUmg39nJAIiUPMJGGwIyAFBvSlU3fACGTZ8AgzXmAXBiIPOeCCtjiVR6HkREgA0Gile1WkWoysHKol90scwMpBqd7kM1s2EiAQAkuFrPxJoIm0DYDgaRECVm87WJtZWuLfForGhWigpMQqydMQD8usF8DiAmQV0AaDE3+WJoIl2qRW1WK/L2tnZxd35m8NHzJ7xirdYZ2SpQ+Upbh5ARIuazAOBiriERhocNfB+kpG90QFrrMQAfOY6jfN/7Y5XOAgB8urZ3vnIE4BsTBMMqGhOG9SQAFJwCrTJvDDZQPDWS2zb4eNg9mIkDINi2VZOj+TYUcBwFZEVyIDOftEeDeN8Tnc091tDLrfYBSO0nqSQzPgDAyOUCx3EkkKVmMo7jKAAM3w8TqR/etKKxHqP1a0s/HinUJgJfZxa5EvB0vD99MNoaeymoFCcCYZ77+eTkr9cdLbZtJcyWN6xoy/6wUvp266bl4dqe4HUAQHBdAc/TiVT6cCQaeyEMipcBHDTAJKO0CAAcWHfIiLWD2LyiIm29QaX4TalYHjs/98WlekH+0z4QAExiIL2XSB6yrOhWYzR0UK7OF2VJqSIIg1LAbF7Pty8fgO+Htfd4oytTADAdvU77ba0xByQfYWNsEAHAkiBMkxbHF2aOXmx6i29uY7o3XodNPnQrS5/gusIpFKiawGrFVW1f3zzr//j8BY5Z0hv5uEa6AAAAAElFTkSuQmCC', 'calendar': 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAADSUlEQVR42tVVy2vcVRT+vnPvZJxMJrEPo8Qq6Ixp8RGb+EIsZqmUCrr4gVJEFP8CFbtzmJ2LunGj4KJCKYI/UUQJiCgdpFiUVBpQSx4FoRRKwUeSzji/ufccF5m0M3k0xoXi2Z17Dnzn++55AP+xEUniAMg2Y/9mhRtZtSqTJ0/Kxd8HbkZf7i217O09xSvfXb48LABQKJy3xXDLcHcMAOr1evg7oFcpV/Y/edO+RxOrTBx8Y23SxrGqbMWAAGx0dHI3SqXn1bjTEF8HeJrANzATkNrJNTM7QvJbEfd1bLc+Wjj7xY+dAnU9QLUqqNX0jvGnxrzjVyKyW1VBEmYGmPZWQgFImCpAQkTQbmUvnj879f4Kk5r2yIEakCSJE8T3YGiGK43bgVg2w6xGfTYbWCoMAsVmrtCfDSwVJGvvNcNsVH0ua/+xI0b92Hn3zp1jzwwDNVstXq4xqenMTKtfnHtYLXyQt6FLhSy7ZKF1IAwufZotl+QigNhuMlsuSWjYLxZaB5YGlz/HjfgTsf2u+L4b4MO9AAxJIgDgu2k3+6LvU/wq5KtZvvFKhhyNDH5xwHlYR0+jgYaS0MgwtFj0BhpoZrFtpPZo2QNQyFwIfbEEw4cQOSYxeBWN4GpaACKNTghwpSMAkjSLuI/ijqIVsSmAc3mLaOZA+3l++rMvtzNQo/sP/QYSJG1TAFztPxSRJK6y0Dhuhkfyrf77f7oHzcpC45gZHuv2ATw+X+4vx9lG0V9vqHpa0EyRphG0GVJPFQo7WkjTSKz3jXYKaRrXVn5dBivSAvPTU292P86dmTq6mW8m0pmPLSUykIrJSX/XYvGIAne38sWXL9yGrDLfeM1gY90+aOPz5eJhm13OAK+qcJtK5H3eAFBVh1CvBwVHSO69cDptrkiGW3t8wYgB+5CmUUV3ARC4uLjxLkoShzTV8vjB487nDoeQvQRxcwzmRUzNhOoYnEbXkYTqECXCKXWXd/5EjHFuz+CDE/U6dHVVcC3YyENP7yxqPOF87gnrtBTIrp/Z2NcQvoeGF+Z+mDqHapWorQfosfIDhyZIlBDWtrDxWscEwHt4yy2dm/7kTPdG3uoI8Z/dr63vAXr+ZDuWprpV5f9P+wsCDKU56LIPiwAAAABJRU5ErkJggg==', 'confirmed': 'iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAADU0lEQVR42o1UX2hbdRT+zu/epMlNapKKhYAPe3OkKIrTTqg0TkSFqIi7cRXGcA95Uii0jUuh/PqTreu22M4i6AbqENStF18myhgFe5/8s/VhD4lEB+LL2g1dWXZr2tz7u8eHzhl1Vb/Hcw6Hj++c7yNsBQbZzrzILCwIAGhks5wHQqVUiP8L27aNrXpSSgGA/l6nO0wKKBUWZMlKWD27GLxTCIAZl0Poc065urLJmAlEfMdFg1KarlKBfXhsfyQamTG7oqmNtRbAjKgVgw40tN8+vvLbd2OucoPOZaKTsqtUUJwaeSeZSb0fBsGllnezYITUY7ZaqfXmer/2/Y/id3UPZ5OPfVWQJes2s9uazG9qYk+V97363kF++egbB7bSaM/BsR175yTvPjR6CgDd0gx0ix4KshS3rPSvxFg6c+DowKCUJgC4SulBKY3evj4OG9/0C0M8C2Y/eXdGeaurO5zKW0v2vG0I2ykKAJzoSu2KJxIx1v4EAOQnEbpKBQDgLS+TUyxqwxRzRHgAqeTMurfmCxb7ACBXy5HILGQEADDxQMtb89k0rwxVK6fqM80uAGRLGVk6edIvHh49DdBP85XqC85rytPtdo2BAQCo1+ss/jwfETgk+IHHYXg/NswzANhRqm1PjU4w0DtfOWaXTpQiYBCINrjjWCKbzTIAhEAjlkyahhlJny4feRjEVJwuf7jnWGWECHsjMF+ybdtoXMny63NvR0mI+whoAEAulyOhJic1AJjr+mzg+9A6rACAU6k+R+CHmMNhJuORTyrTq9h5b9RVKlhu/rw7kUmlIegDAFjE4uZD2rZtOI6j7UMjs1Y6NezdaD792Xj1/PNHxrp16JlfVN5dBQFg4MXx4WysJ/69DvSP8dbVx7dhW1u9qUIDAOq1GiQg7tHR81e59VQsaY1vH+wXYWhc/Hz8+HUAKMiS9eAzTwx1JWNniYhYt578eOLEL/l8ntxFt+MrGSQnJX2L68lUIjFrdSf2t2560IG+BMAnou2JnnSydaN5Qa+1X3HU7OU/fPlP0zIIBAaAoenyoyHREDMPkCAQ4wcGfbry5dfnXNcNpJTi3yOFQdzpn62j5D9ipMN/12o56q3XGQCu5XLU29fHTrEYbsr+V/wOG+5+ZpEx0B4AAAAASUVORK5CYII=', 'pending': 'iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAACuUlEQVR42pVUXUhTYRh+3m9nTptbv7IUIioQcjfVZXUZFHXTwGkgVlJpRURFXXTTdxZ0UWJ5+qGW00q6iE1TE4Xw4khdByUt8iIpKiWGTtrm8pztvF24lflHPlcfvB/v+z3P+zwfYREwMxERALCu68ogAAwOWoFAwML/IhwO27BM0GIFqWnussJNmfJyl/H+U/ya4igaMdLcV7oqORaNRklV1SwR8YKNpGRRVvbGZhZ8O1rsXNkcn5w4Nfl96OnaDdtfK3Zlh2kYMcOR3Hrp8OHU3MHKv3QiGPtpP1Rc6NKmf01fYcaAqqpMRLuuh7pdBUxbLtbWThUa7kNJI/Xy8umaeE5LnkepqSlcdDfUsXHuS/+ewwW3Q11f7rR2PwMAybkaMxMAhLq7XXdbe57dbO3YDADBYNCOXC1/LxgM2gHg1qOube2dr1hr69qZZyMikYgAgOR4do/d4agmYbOklGJ0dDSL2WIScUNDgwkA5+t8bycmxg9ksuZHAPD7/ZaIx+MCAIhp73Q69el8ne8zoGJpvzCdO+HrX6OkpvJDRH19fQYAsmTdsAgHASAQAC9qC11XAGLt4fOrPzMrXwGAPxy2iZzidOFY5cja1evGNa3fsYS98CEWYymlIEH7iBADgIqSEhI5sbm5pceTSCRGuSi9HwDPTJ4XG1ERjbLb63UAtJ4gggDgjcVmGORXqLV0Bu+1vUg0t/R48pvSdV0BeN4TGxvbnbOjRLMCypJZlDzpvc8ZK+BxGz+qqqqyf7RhFu4HkdIVTudj0zCGzx73nWFmQUTWklnTQs8HbDZli11RetNTySYWitPlLB4yTCNqmum6ia+V71QVnHf13EYkpW7zemM8llB2C1KqixyFu34ZqSPTTs+w05zcc7Jmfx8AC8yEhaKxHEgpxbL+JKnrin9GUPobbF5Qjt8x5Ux4g9xTUwAAAABJRU5ErkJggg=='}
SKIN['refresh']='iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAC40lEQVR42tVVS2tTQRT+zpm5KaZVcGHATSpNYiQgJr0qWJBbqKBNio/FxZUbdeEPEDcFQ0ERF4KICxWXgossxAdFi5uLCILUCmrctIJPNIKgGNs8Zo6LNLbYpI3ixgOzmjPfeX3fGeD/sDw3zlKjDhEIvr8AUEgJMGb/RWoE31dt7tjzPO26rhPPZG/E03tOLlTTUQV5bma53h0Jh4FNLNJNxFZZ8+7l1Pjr5l23tWUBpmamxvsXvwMAvRx4dHNurRPCCRY5zCoUIW7kY+pAoj8XWODMzOSde/FMtkRAuRWSbge+YfPupOPQbe2sStQq5U/12tw1Ak0LECbAZaWGGPDi6eHTAqkRiDoIkGdgTPrckagCTTCraHXux2hXtftCsVj43vSKp4cvgXmIrAU7XaNEhHp17l2HFUDYmCu6KxytVGePvXo6fhkA4Hk69TnC69aV7PtvqIjIQ2vNDzLGstKrQXJreb7Ms6UvM7w1ue2AxDLZCQBwXdf5Azq3r8ArlSgAwIJ9rJSgThcBUE9PjwCQpa1cbGMC5KmVNn4FCCKRJshGU6+SMvwMgATBoAWC3561EtmYtBTLkgEAGiKwUqv9C6Xy4hY1lEcfWDtiQ05vQ8lF6mB2tGKAyHyLrMJdAhOZ2iEAknoB1XaNIM8oFMzSGbVeFQQAvZ7Xpb92P1daR01lbsfMs4lJ13Wdyb4+i0JK4BfJK5UoCII6ACS25nY5uvak+GjiyzyGrEjVRDq3K7ltvyT6R94m+nM7W7kmk3tXxzLZ86mBgxJLZ483pOLplde17ysUCiae3nOEdegqQLCmfl1gb4J4GkbWMGNAiI6GQuEN1Ur5QZXNwTeT9z4u8GSlbTofJLZl9yAp56zWznZiBWsNCARiRr06OyvAOXwzp6an71batYeWbVdjgIilswPMPCDW9gqoTCTPaxr3Xz8e/7gIR/6CxW0/m44o2umXSfB9burkl/KDwPxl1v+Z/QSqvBmZTPtpwgAAAABJRU5ErkJggg=='
DAY_COLORS=('#f7faff',)*5+('#e6efff','#faedef')
def month_dates(year,month):
    rows=calendar.Calendar(firstweekday=0).monthdayscalendar(year,month)
    # Reserve six weeks so navigation never moves the event list.
    return [dt.date(year,month,d) if d else None for week in rows+[[0]*7]*(6-len(rows)) for d in week]
def move_month(day,delta):
    n=day.year*12+day.month-1+delta;y,m=divmod(n,12)
    if not 1<=y<=9999:return day
    return dt.date(y,m+1,min(day.day,calendar.monthrange(y,m+1)[1]))
def events_on(entries,date):
    return sorted((x for x in entries if not x.get('cancelled') and x.get('date')==date),key=lambda x:x.get('start') or '99:99')
def rounded(c,x1,y1,x2,y2,r,fill,outline='',width=1):
    pts=[x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1]
    return c.create_polygon(*pts,smooth=True,splinesteps=24,fill=fill,outline=outline,width=width)
def glass_button(owner,text,cmd,background='#f7faff',foreground='#18263e'):
    return tk.Button(owner,text=text,command=cmd,bg=background,fg=foreground,activebackground='#cee1fb',
                     activeforeground='#152640',relief='flat',borderwidth=0,highlightthickness=0,
                     font=('Malgun Gothic',10,'bold'),padx=8,pady=3,cursor='hand2')
def transparency(value):
    try:return max(0,min(16,int(value)))
    except (ValueError,TypeError):return 7
def upcoming_rows(data,date,offset=0):
    flat=[(d,x) for d,xs in display_days(data,date) for x in xs]
    bound=min(max(offset,0),max(0,len(flat)-4))
    return flat[bound:bound+4],bound,len(flat)

class UpdateRedirectGuard(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def fetch_release(url,limit):
    opener=urllib.request.build_opener(UpdateRedirectGuard())
    if url.endswith('/main/manifest.json'):
        url+='?check='+uuid.uuid4().hex
    with opener.open(urllib.request.Request(url,headers={'Accept':'application/octet-stream','Cache-Control':'no-cache'}),timeout=18) as response:
        raw=response.read(limit+1)
    if len(raw)>limit:raise ValueError('Release file exceeds limit.')
    return raw

def replace_widget(path,payload):
    # Compiles but does not run the downloaded inventory; preferences stay untouched.
    compile(payload,str(path),'exec')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            temp=Path(f.name);f.write(payload);f.flush();os.fsync(f.fileno())
        temp.replace(path)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)

def check_update(path,current=WIDGET_VERSION,get=fetch_release,enabled=UPDATE_CHANNEL_READY):
    if not enabled:return 'GitHub 업데이트 채널 준비 중'
    try:
        current_source=path.read_bytes()
        installed=re.search(rb'^WIDGET_VERSION=\(([0-9]+), *([0-9]+), *([0-9]+)\)',current_source,re.M)
        on_disk=tuple(map(int,installed.groups())) if installed else current
        manifest=json.loads(get(UPDATE_ROOT+'refs/heads/main/manifest.json',16384))
        if not isinstance(manifest,dict) or manifest.get('format')!=1:return '업데이트 정보 확인 실패'
        ver=manifest.get('version');sha=manifest.get('sha256');commit=manifest.get('commit')
        if not isinstance(ver,str) or not re.fullmatch(r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}',ver):return '업데이트 정보 확인 실패'
        if not isinstance(sha,str) or not re.fullmatch(r'[0-9a-f]{64}',sha):return '업데이트 정보 확인 실패'
        if not isinstance(commit,str) or not re.fullmatch(r'[0-9a-f]{40}',commit):return '업데이트 정보 확인 실패'
        version=tuple(map(int,ver.split('.')))
        if version<=on_disk:
            return UPDATE_READY if on_disk>current else '프로그램 최신'
        data=get(UPDATE_ROOT+commit+'/quietagenda-widget.py',524288)
        incoming=re.search(rb'^WIDGET_VERSION=\(([0-9]+), *([0-9]+), *([0-9]+)\)',data,re.M)
        if hashlib.sha256(data).hexdigest()!=sha or not incoming or tuple(map(int,incoming.groups()))!=version:
            return '업데이트 파일 검증 실패'
        # The previous program can be recovered without touching schedules or settings.
        replace_widget(path.with_suffix('.py.previous'),current_source)
        replace_widget(path,data)
        return UPDATE_READY
    except (OSError,ValueError,TypeError,SyntaxError):
        return 'GitHub 업데이트 확인 실패'

def restart_command(executable,script,reopen_date=None,windows=False):
    executable=Path(executable)
    if windows and executable.name.lower()=='python.exe':
        pythonw=executable.with_name('pythonw.exe')
        if pythonw.is_file():executable=pythonw
    args=[str(executable),str(Path(script).resolve())]
    if reopen_date is not None:
        args+=['--calendar-date',reopen_date.isoformat()]
    return args

def calendar_arg(argv):
    try:
        at=argv.index('--calendar-date')
        return dt.date.fromisoformat(argv[at+1])
    except (ValueError,IndexError):
        return None

class SyncCadence:
    """Hour interval, local change, and manual click share the same entry point."""
    def __init__(self,action):
        self.action=action
    def automatic_tick(self):
        return self.action('hourly')
    def changed(self):
        return self.action('changed')
    def manual(self):
        return self.action('manual')

def fit_work_area(x,y,w,h,area):
    left,top,right,bottom=area
    return min(max(x,left),max(left,right-w)),min(max(y,top),max(top,bottom-h))

class WindowsPositions:
    """Use signed desktop coordinates instead of Tk edge-relative negative geometry."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes as wt
        self.ct=ctypes;self.wt=wt;self.api=ctypes.windll.user32
        class MonitorInfo(ctypes.Structure):
            _fields_=[('cbSize',wt.DWORD),('rcMonitor',wt.RECT),('rcWork',wt.RECT),('dwFlags',wt.DWORD)]
        self.info_type=MonitorInfo
        self.api.GetAncestor.argtypes=(wt.HWND,wt.UINT);self.api.GetAncestor.restype=wt.HWND
        self.api.GetWindowRect.argtypes=(wt.HWND,ctypes.POINTER(wt.RECT));self.api.GetWindowRect.restype=wt.BOOL
        self.api.GetCursorPos.argtypes=(ctypes.POINTER(wt.POINT),);self.api.GetCursorPos.restype=wt.BOOL
        self.api.MonitorFromRect.argtypes=(ctypes.POINTER(wt.RECT),wt.DWORD);self.api.MonitorFromRect.restype=wt.HMONITOR
        self.api.GetMonitorInfoW.argtypes=(wt.HMONITOR,ctypes.POINTER(MonitorInfo));self.api.GetMonitorInfoW.restype=wt.BOOL
        self.api.SetWindowPos.argtypes=(wt.HWND,wt.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wt.UINT)
        self.api.SetWindowPos.restype=wt.BOOL
    def hwnd(self,w):
        inner=w.winfo_id()
        return self.api.GetAncestor(inner,2) or inner
    def position(self,w):
        r=self.wt.RECT()
        if self.api.GetWindowRect(self.hwnd(w),self.ct.byref(r)):return r.left,r.top
        return w.winfo_x(),w.winfo_y()
    def pointer(self,event):
        p=self.wt.POINT()
        return (p.x,p.y) if self.api.GetCursorPos(self.ct.byref(p)) else (event.x_root,event.y_root)
    def place(self,w,x,y,width,height,fit=False):
        if fit:
            r=self.wt.RECT(x,y,x+width,y+height)
            monitor=self.api.MonitorFromRect(self.ct.byref(r),2)
            mi=self.info_type();mi.cbSize=self.ct.sizeof(mi)
            if monitor and self.api.GetMonitorInfoW(monitor,self.ct.byref(mi)):
                a=mi.rcWork;x,y=fit_work_area(x,y,width,height,(a.left,a.top,a.right,a.bottom))
        return bool(self.api.SetWindowPos(self.hwnd(w),None,x,y,0,0,0x0015))

class Widget:
    def __init__(self,root):
        self.root=root;self.drag=None;self.adjusting_alpha=False;self.last_key=None;self.feed=[];self.offset=0;self.actions=[];self.form=None;self.calendar_win=None;self.redraw_calendar=None;self.pref=read_json(PREF) or {}
        self.winpos=WindowsPositions() if sys.platform=='win32' else None
        self.alpha=transparency(self.pref.get('transparency',7))
        self.sync_notice=None;self.refresh_feedback=None;self.refresh_feedback_job=None
        self.sync=SyncCadence(self.sync_cycle)
        self.update_running=False;self.restart_pending=False;self.opacity_win=None;self.calendar_cursor=None;self.update_results=queue.Queue();self.update_msg='GitHub 버전 확인 대기'
        root.title('QuietAgenda 위젯');root.geometry(f'{W}x{H}');root.resizable(False,False)
        root.overrideredirect(True);root.attributes('-topmost',True)
        self.key='#f5f6f9' if sys.platform=='win32' else '#eaedf2'
        root.configure(bg=self.key)
        if sys.platform=='win32':
            try:root.wm_attributes('-transparentcolor',self.key)
            except tk.TclError:pass
        root.wm_attributes('-alpha',1-self.alpha/100)
        self.position(self.pref.get('x'),self.pref.get('y'))
        self.c=tk.Canvas(root,width=W,height=H,bg=self.key,highlightthickness=0)
        self.c.pack(fill='both',expand=True)
        self.skin={k:tk.PhotoImage(master=root,data=data,format='png') for k,data in SKIN.items()}
        self.c.bind('<ButtonPress-1>',self.grab);self.c.bind('<B1-Motion>',self.move);self.c.bind('<ButtonRelease-1>',self.drop)
        self.c.bind('<Button-3>',self.menu);self.c.bind('<MouseWheel>',self.scroll)
        root.bind('<Escape>',lambda _:self.close());root.bind('<Up>',lambda _:self.shift(-1));root.bind('<Down>',lambda _:self.shift(1))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.ready=False
        self.refresh()
        self.root.after(CHECK_SECONDS*1000,self.poll)
        self.watch_local_changes()
        restored=calendar_arg(sys.argv)
        if restored:self.root.after_idle(lambda:self.open_calendar(restored))
    def position(self,x,y):
        if not (isinstance(x,int) and isinstance(y,int) and abs(x)<64000 and abs(y)<64000):x,y=60,65
        if self.winpos:
            # Wait until Tk has mapped the top-level, then use its real wrapper HWND.
            self.root.geometry('+60+65')
            self.root.after_idle(lambda:self.winpos.place(self.root,x,y,W,H,fit=True))
        elif -490<x<self.root.winfo_screenwidth()-32 and -214<y<self.root.winfo_screenheight()-24:
            self.root.geometry(f'{x:+d}{y:+d}')
        else:self.root.geometry('+60+65')
    def actual_position(self,w):
        return self.winpos.position(w) if self.winpos else (w.winfo_x(),w.winfo_y())
    def start_drag(self,w,e):
        x,y=self.actual_position(w)
        cx,cy=self.winpos.pointer(e) if self.winpos else (e.x_root,e.y_root)
        return cx-x,cy-y
    def move_drag(self,w,e,drag):
        cx,cy=self.winpos.pointer(e) if self.winpos else (e.x_root,e.y_root)
        x,y=cx-drag[0],cy-drag[1]
        if self.winpos:self.winpos.place(w,x,y,w.winfo_width(),w.winfo_height())
        else:w.geometry(f'{x:+d}{y:+d}')
    def grab(self,e):
        if SLIDER_X1-9<=e.x<=SLIDER_X2+9 and abs(e.y-SLIDER_Y)<=9:
            self.drag=None;self.adjusting_alpha=True;self.slide_alpha(e.x)
            return 'break'
        for x,y,w,h,fn in reversed(self.actions):
            if x<=e.x<=x+w and y<=e.y<=y+h:
                self.drag=None;fn();return 'break'
        self.drag=self.start_drag(self.root,e)
    def slide_alpha(self,x):
        self.alpha=transparency(round(16*(x-SLIDER_X1)/(SLIDER_X2-SLIDER_X1)))
        self.root.wm_attributes('-alpha',1-self.alpha/100)
        self.render()
    def move(self,e):
        if self.adjusting_alpha:self.slide_alpha(e.x);return 'break'
        if self.drag:self.move_drag(self.root,e,self.drag)
    def drop(self,_):
        if self.adjusting_alpha:
            self.adjusting_alpha=False
            try:self.save_preferences()
            except OSError:pass
            return 'break'
        if self.drag:
            self.drag=None
            try:self.save_preferences()
            except OSError:pass
    def shift(self,n):
        _,bound,_=upcoming_rows(self.feed,today(),self.offset+n)
        if bound!=self.offset:self.offset=bound;self.render()
    def scroll(self,e):self.shift(-1 if e.delta>0 else 1);return 'break'
    def menu(self,e):
        menu=tk.Menu(self.root,tearoff=False)
        menu.add_command(label='지금 동기화',command=self.manual_sync)
        menu.add_separator()
        menu.add_command(label='투명도 조절',command=self.opacity_dialog)
        menu.add_command(label='시작 메뉴에 설치',command=lambda:install(self.root))
        menu.add_separator()
        menu.add_command(label='닫기',command=self.close)
        try:menu.tk_popup(e.x_root,e.y_root)
        finally:menu.grab_release()
    def opacity_dialog(self):
        w=tk.Toplevel(self.root);self.opacity_win=w;w.title('위젯 투명도');w.geometry('224x85');w.attributes('-topmost',True)
        w.resizable(False,False);x=self.root.winfo_x()+10;y=self.root.winfo_y()+35
        w.geometry(f'{x:+d}{y:+d}')
        def set_alpha(v):self.alpha=int(float(v));self.root.wm_attributes('-alpha',1-self.alpha/100);self.render()
        tk.Scale(w,from_=0,to=16,orient='horizontal',length=180,command=set_alpha,label='투명도 (%)').pack(padx=12,pady=6)
        slider=w.winfo_children()[0];slider.set(self.alpha)
    def save_preferences(self):
        values={k:v for k,v in self.pref.items() if k!='automatic_sync'}
        x,y=self.actual_position(self.root)
        atomic_json(PREF,{**values,'transparency':self.alpha,'x':x,'y':y})
    def set_sync_notice(self,text):
        if self.sync_notice is not None and self.sync_notice.winfo_exists():
            self.sync_notice.configure(text=text)
    def sync_cycle(self,reason):
        result=self.refresh(force=reason=='manual')
        if not self.update_running and UPDATE_CHANNEL_READY:
            self.update_running=True
            def work():self.update_results.put(check_update(Path(__file__).resolve()))
            threading.Thread(target=work,name='quietagenda-update',daemon=True).start()
        if reason!='manual':return result
        if result is False:label='PC 일정 파일을 읽지 못했어요.'
        elif not self.ready:label='아직 이 PC에 불러올 일정이 없어요.'
        else:label='이 PC의 최신 일정을 확인했어요.'
        self.set_sync_notice(label+'  ·  iPhone 미연결')
        self.refresh_feedback=label
        if self.refresh_feedback_job is not None:self.root.after_cancel(self.refresh_feedback_job)
        self.refresh_feedback_job=self.root.after(3800,self.clear_refresh_feedback)
        self.render()
        return result
    def manual_sync(self):
        return self.sync.manual()
    def clear_refresh_feedback(self):
        self.refresh_feedback=None;self.refresh_feedback_job=None;self.render()
    def close(self):
        try:self.save_preferences()
        except OSError:pass
        self.root.destroy()
    def poll(self):
        self.sync.automatic_tick()
        self.root.after(CHECK_SECONDS*1000,self.poll)
    def restart_if_ready(self):
        if not self.restart_pending:return False
        if any(w is not None and w.winfo_exists() for w in (self.form,self.opacity_win)) or self.drag is not None or self.adjusting_alpha:
            return False
        day=self.calendar_cursor[0] if self.calendar_cursor and self.calendar_win and self.calendar_win.winfo_exists() else None
        try:
            self.save_preferences()
            args=restart_command(sys.executable,__file__,day,windows=sys.platform=='win32')
            subprocess.Popen(args, close_fds=True,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if sys.platform=='win32' else 0,
                start_new_session=(sys.platform!='win32'))
        except (OSError,ValueError):
            self.restart_pending=False
            self.set_sync_notice('업데이트는 받았지만 자동 재실행에 실패했어요.')
            self.refresh_feedback='자동 재실행 실패 · 위젯을 다시 열어 주세요'
            self.render()
            return False
        self.restart_pending=False
        self.root.destroy()
        return True
    def watch_local_changes(self):
        # Local file change detection only. No program network check unless data really changed.
        key=self.data_key()
        if key!=self.last_key:
            if self.last_key is not None and key[:2]!=self.last_key[:2]:self.sync.changed()
            else:self.refresh()
        try:
            self.update_msg=self.update_results.get_nowait()
            self.update_running=False
            if self.update_msg==UPDATE_READY:self.restart_pending=True
            self.set_sync_notice(self.update_msg+'  ·  iPhone 미연결')
            self.refresh_feedback=self.update_msg;self.render()
            if self.refresh_feedback_job is not None:self.root.after_cancel(self.refresh_feedback_job)
            self.refresh_feedback_job=self.root.after(4500,self.clear_refresh_feedback)
        except queue.Empty:pass
        if not self.restart_if_ready():self.root.after(1200,self.watch_local_changes)
    @staticmethod
    def data_key():
        def stamp(p):
            try:return p.stat().st_mtime_ns
            except OSError:return None
        return stamp(FEED),stamp(QUEUE),today()
    def refresh(self,force=False):
        key=self.data_key()
        if not force and key==self.last_key:return True
        msg=read_json(FEED) if key[0] else None
        entries=msg.get('entries') if isinstance(msg,dict) and msg.get('version')==1 else None
        if key[0] is not None and not isinstance(entries,list):return False
        ops=queued_ops()
        # Re-read after scanning the queue if the server committed a feed during the scan.
        if key[0]!=self.data_key()[0]:return False
        self.feed=overlay(entries or [],ops)
        self.ready=isinstance(entries,list) or bool(ops)
        self.last_key=key;self.render()
        if self.calendar_win and self.calendar_win.winfo_exists() and self.redraw_calendar:self.redraw_calendar()
        return True
    def set_status(self,event):
        eid=event.get('id')
        if not isinstance(eid,str) or not EVENT_ID.fullmatch(eid):
            messagebox.showinfo('상태 변경','업데이트한 PC 일정표를 한 번 열면 이 일정의 상태를 바꿀 수 있어요.',parent=self.root)
            return
        try:write_op('status',eventId=eid,confirmed=not (event.get('confirmed') is True))
        except OSError:messagebox.showerror('저장 실패','이 PC에 상태를 기록하지 못했습니다.',parent=self.root);return
        self.last_key=None;self.sync.changed()
    def glass_popup(self,title,width,height,opacity=.96):
        w=tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes('-topmost',True)
        w.configure(bg=self.key)
        if sys.platform=='win32':
            try:w.wm_attributes('-transparentcolor',self.key)
            except tk.TclError:pass
        w.wm_attributes('-alpha',opacity)
        self.root.update_idletasks()
        rx,ry=self.actual_position(self.root)
        x,y=rx+8,ry+42
        if self.winpos:w.geometry(f'{width}x{height}')
        else:
            x,y=fit_work_area(x,y,width,height,(0,0,w.winfo_screenwidth(),w.winfo_screenheight()))
            w.geometry(f'{width}x{height}{x:+d}{y:+d}')
        c=tk.Canvas(w,bg=self.key,highlightthickness=0)
        c.pack(fill='both',expand=True)
        rounded(c,4,5,width-8,height-8,22,'#dee7f3')
        rounded(c,3,3,width-9,height-10,22,'#edf3fb',outline='#ffffff',width=2)
        rounded(c,10,10,width-16,66,16,'#f7faff')
        c.create_line(24,14,width-30,14,fill='#ffffff',width=2)
        c.create_text(23,39,anchor='w',text=title,font=('Malgun Gothic',14,'bold'),fill='#18263e')
        drag=[]
        def grab(e):drag[:]=self.start_drag(w,e)
        def move(e):
            if drag:self.move_drag(w,e,drag)
        c.bind('<ButtonPress-1>',grab)
        c.bind('<B1-Motion>',move)
        close=glass_button(w,'×',w.destroy,background='#e4ebf5')
        c.create_window(width-39,39,window=close,width=34,height=28)
        body=tk.Frame(w,bg='#edf3fb')
        c.create_window(20,76,window=body,width=width-48,height=height-105,anchor='nw')
        w.bind('<Escape>',lambda _:w.destroy())
        w.deiconify()
        if self.winpos:w.after_idle(lambda:self.winpos.place(w,x,y,width,height,fit=True) if w.winfo_exists() else None)
        w.lift()
        return w,body
    def open_calendar(self,selected_day=None):
        if self.calendar_win and self.calendar_win.winfo_exists():
            self.calendar_win.lift();self.calendar_win.focus_force();return
        self.calendar_win,body=self.glass_popup('일정 달력',456,548)
        cursor=[selected_day or dt.date.fromisoformat(today())];self.calendar_cursor=cursor
        nav=tk.Frame(body,bg='#edf3fb');nav.pack(fill='x',pady=(1,8))
        month=tk.Label(nav,bg='#edf3fb',fg='#18263e',font=('Malgun Gothic',13,'bold'))
        month.pack(side='left',padx=8)
        def show_month(delta):
            cursor[0]=move_month(cursor[0],delta);draw()
        for title,cmd in (('›',lambda:show_month(1)),('‹',lambda:show_month(-1))):
            glass_button(nav,title,cmd).pack(side='right',padx=2)
        def go_today():
            cursor[0]=dt.date.fromisoformat(today());draw()
        glass_button(nav,'오늘',go_today).pack(side='right',padx=5)
        grid=tk.Frame(body,bg='#edf3fb')
        grid.pack(fill='x')
        for i in range(7):grid.grid_columnconfigure(i,weight=1,uniform='weekday')
        bar=tk.Frame(body,bg='#edf3fb');bar.pack(fill='x',pady=(10,3))
        selected=tk.Label(bar,bg='#edf3fb',fg='#152640',font=('Malgun Gothic',10,'bold'))
        selected.pack(side='left')
        glass_button(bar,'+ 일정 등록',lambda:self.add_dialog(cursor[0].isoformat()),
                     background='#dfeaff').pack(side='right')
        actions=tk.Frame(body,bg='#edf3fb');actions.pack(side='bottom',fill='x',pady=(5,0))
        self.sync_notice=tk.Label(actions,text='iPhone 미연결  ·  '+self.update_msg,
            anchor='w',bg='#edf3fb',fg='#41516a',font=('Malgun Gothic',8))
        self.sync_notice.pack(fill='x',padx=4,pady=(3,0))
        listing=tk.Frame(body,bg='#edf3fb');listing.pack(fill='both',expand=True)
        sc=tk.Scrollbar(listing)
        box=tk.Listbox(listing,bg='#f7faff',fg='#25364f',borderwidth=0,highlightthickness=0,
                       activestyle='none',exportselection=False,font=('Malgun Gothic',10),
                       yscrollcommand=sc.set)
        sc.configure(command=box.yview);sc.pack(side='right',fill='y');box.pack(side='left',fill='both',expand=True)
        def pick(value):
            cursor[0]=value;draw()
        def draw():
            d=cursor[0]; month.configure(text=f'{d.year}년 {d.month}월')
            for item in grid.winfo_children():item.destroy()
            for i,s in enumerate('월화수목금토일'):
                tk.Label(grid,text=s,bg=DAY_COLORS[i],fg='#25364f',font=('Malgun Gothic',9,'bold')).grid(row=0,column=i,sticky='ew',padx=1,pady=(0,3))
            for i,cell in enumerate(month_dates(d.year,d.month)):
                col=i%7; row=i//7+1
                if cell is None:
                    tk.Label(grid,text=' ',bg=DAY_COLORS[col]).grid(row=row,column=col,padx=1,pady=1,sticky='nsew',ipady=3)
                    continue
                its=events_on(self.feed,cell.isoformat())
                bg='#cfe2ff' if cell==d else '#ddeafb' if cell.isoformat()==today() else DAY_COLORS[col]
                glass_button(grid,f'{cell.day}'+(' ·' if its else ''),lambda day=cell:pick(day),background=bg).grid(row=row,column=col,sticky='ew',padx=1,pady=1)
            selected.configure(text=f'{d.month}월 {d.day}일 일정')
            box.delete(0,'end')
            rows=events_on(self.feed,d.isoformat())
            for event in rows:
                label=' '.join(str(event.get('title') or '미정').split())
                box.insert('end',f"{event.get('start') or '미정'}  {label}")
            if not rows:box.insert('end','등록된 일정이 없어요.')
        self.redraw_calendar=draw
        draw()
    def add_dialog(self,selected_date=None):
        if self.form and self.form.winfo_exists():self.form.lift();self.form.focus_force();return
        w,grid=self.glass_popup('일정 등록',408,415,.98)
        self.form=w
        grid.columnconfigure(1,weight=1)
        date=tk.StringVar(w,value=selected_date or today()); start=tk.StringVar(w);end=tk.StringVar(w)
        sm=tk.StringVar(w,value='미정');em=tk.StringVar(w,value='없음');loc=tk.StringVar(w);people=tk.StringVar(w)
        field=dict(bg='#f9fbff',fg='#18263e',insertbackground='#18263e',relief='flat',highlightbackground='#d9e4f4',highlightcolor='#8aafdf',highlightthickness=1,font=('Malgun Gothic',10))
        title=tk.Text(grid,height=3,wrap='word',padx=8,pady=6,**field)
        def entry(v,**opts):return tk.Entry(grid,textvariable=v,**field,**opts)
        def row(n,label,control):
            tk.Label(grid,text=label,bg='#edf3fb',fg='#25364f',font=('Malgun Gothic',10,'bold')).grid(row=n,column=0,padx=(0,10),pady=4,sticky='nw')
            control.grid(row=n,column=1,pady=4,sticky='ew')
        row(0,'날짜',entry(date))
        times=tk.Frame(grid,bg='#edf3fb');row(1,'시간',times)
        def clock(n,l,mode,v,options):
            tk.Label(times,text=l,bg='#edf3fb',fg='#25364f',font=('Malgun Gothic',10)).grid(row=n,column=0,sticky='w',padx=(0,7))
            m=ttk.Combobox(times,textvariable=mode,values=options,state='readonly',width=8)
            a=tk.Entry(times,textvariable=v,width=8,disabledbackground='#eef2f8',**field)
            m.grid(row=n,column=1,padx=(0,6),pady=2);a.grid(row=n,column=2,pady=2)
            def changed(_=None):a.configure(state='normal' if mode.get()=='시간 선택' else 'disabled')
            m.bind('<<ComboboxSelected>>',changed);changed()
        clock(0,'시작',sm,start,('미정','시간 선택'));clock(1,'종료',em,end,('없음','미정','시간 선택'))
        row(2,'장소',entry(loc));row(3,'대상',entry(people));row(4,'내용',title)
        error=tk.Label(grid,text='',bg='#edf3fb',fg='#902533',wraplength=260,justify='left');error.grid(row=5,column=1,sticky='w')
        def save():
            try:
                d=date.get().strip()
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',d):raise ValueError('날짜는 YYYY-MM-DD로 입력해 주세요.')
                dt.date.fromisoformat(d)
                st=start.get().strip() if sm.get()=='시간 선택' else None
                et=end.get().strip() if em.get()=='시간 선택' else None
                if (st is not None and not TIME.fullmatch(st)) or (et is not None and not TIME.fullmatch(et)):raise ValueError('시간은 HH:MM으로 입력해 주세요.')
                if st is not None and et is not None and et<=st:raise ValueError('종료 시간은 시작보다 늦어야 해요.')
                location=loc.get().strip();target=people.get().strip();content=title.get('1.0','end-1c').strip()
                if len(location)>140 or len(target)>140 or len(content)>300:raise ValueError('내용 300자, 장소·대상은 각 140자까지예요.')
                write_op('add',event={'id':'event-'+str(uuid.uuid4()),'date':d,'start':st,'end':et,
                    'startMode':'known' if st is not None else 'unknown',
                    'endMode':'known' if et is not None else ('unknown' if em.get()=='미정' else 'none'),
                    'location':location,'people':target,'title':content,'confirmed':False})
            except ValueError as e:error.configure(text=str(e));return
            except OSError:error.configure(text='이 PC에 일정을 저장하지 못했습니다.');return
            w.destroy();self.last_key=None;self.sync.changed()
        glass_button(grid,'저장',save,background='#d3e4ff').grid(row=6,column=1,sticky='e',pady=(8,0))
        w.bind('<Control-Return>',lambda _:save())
        w.after_idle(lambda: title.focus_force() if title.winfo_exists() else None)
    def txt(self,x,y,value,font,fill,maxw=None,**kw):
        value=' '.join(str(value or '미정').split()) or '미정'
        if maxw:
            m=tkfont.Font(self.root,font=font)
            if m.measure(value)>maxw:
                while value and m.measure(value+'…')>maxw:value=value[:-1]
                value+='…'
        return self.c.create_text(x,y,text=value,font=font,fill=fill,anchor='w',**kw)
    def icon(self,x,kind,fn):
        self.c.create_image(x,29,image=self.skin[kind])
        self.actions.append((x-16,13,32,32,fn))
    def reset(self):self.offset=0;self.render()
    def render(self):
        c=self.c;c.delete('all');self.actions=[]
        ink='#16253e'; muted='#41516a'
        family='Malgun Gothic';r=(family,TABLE_PT);label=(family,TABLE_PT-1)
        rounded(c,2,3,W-7,H-7,24,'#e4edf8')
        rounded(c,1,1,W-8,H-9,23,'#f1f6fe',outline='#ffffff',width=2)
        rounded(c,12,10,W-19,49,15,'#f8fbff')
        c.create_line(26,13,W-32,13,fill='#ffffff',width=2)
        d0=today();d=dt.date.fromisoformat(d0);week='월화수목금토일'
        self.txt(17,30,f'{d.month}월 {d.day}일 {week[d.weekday()]}요일',(family,TABLE_PT+1,'bold'),ink)
        self.icon(W-97,'add',self.add_dialog)
        self.icon(W-63,'calendar',self.open_calendar)
        self.icon(W-29,'refresh',self.manual_sync)
        for i,heading in enumerate(('날짜','시간','장소','대상','내용')):self.txt(COLS[i],57,heading,label,muted)
        rows,self.offset,total=upcoming_rows(self.feed,d0,self.offset)
        if not rows:self.txt(17,88,'다가오는 일정이 없어요.' if self.ready else '위젯에서 +를 눌러 등록할 수 있어요.',r,muted)
        for i,(date,e) in enumerate(rows):
            y=86+i*29; nd=dt.date.fromisoformat(date)
            if i==0:rounded(c,13,y-11,W-16,y+11,9,'#e0ebfa')
            self.txt(COLS[0],y,f'{nd.day}{week[nd.weekday()]}',r,ink,40)
            start=e.get('start')
            if isinstance(start,str) and len(start)==5 and start[2]==':':
                self.txt(COLS[1],y,start[:2],r,ink)
                dx=tkfont.Font(self.root,font=r).measure(start[:2])+2
                self.txt(COLS[1]+dx,y-4,start[3:],(family,TABLE_PT-2),ink)
            else:self.txt(COLS[1],y,'미정',r,ink,58)
            for j,(value,w) in enumerate(((e.get('location'),80),(e.get('people'),54),(e.get('title'),151))):
                self.txt(COLS[2+j],y,value,r,muted if j==1 else ink,w)
            c.create_image(W-26,y,image=self.skin['confirmed' if e.get('confirmed') is True else 'pending'])
            self.actions.append((W-42,y-13,32,26,lambda event=e:self.set_status(event)))
        if self.refresh_feedback:
            c.create_text(17,H-17,text=self.refresh_feedback,anchor='w',font=(family,-11),fill=muted,width=195)
        c.create_text(SLIDER_X1-10,SLIDER_Y,text='투명도',anchor='e',font=(family,-11),fill=muted)
        c.create_line(SLIDER_X1,SLIDER_Y,SLIDER_X2,SLIDER_Y,fill='#c9d8e9',width=3,capstyle='round')
        handle=SLIDER_X1+(SLIDER_X2-SLIDER_X1)*self.alpha/16
        if handle>SLIDER_X1:c.create_line(SLIDER_X1,SLIDER_Y,handle,SLIDER_Y,fill='#809bbb',width=3,capstyle='round')
        c.create_oval(handle-4,SLIDER_Y-4,handle+4,SLIDER_Y+4,fill='#587392',outline='#f8fbff',width=1)
        if total>4:c.create_text(W-165,H-18,text=f'{self.offset+1}–{self.offset+len(rows)} / {total}',anchor='e',font=(family,-11),fill=muted)
if __name__=='__main__':
    root=tk.Tk()
    if '--install' in sys.argv:root.withdraw();install(root);root.destroy()
    else:Widget(root);root.mainloop()
