import manager as mod
from pathlib import Path
import uuid
root=Path.cwd()/uuid.uuid4().hex
mod.app_data_root=lambda:root/'data'
mod.hunt_running=lambda:False
mod.TEST=True
m=mod.HuntAccountManager(None,root)
m.profile_file.mkdir(parents=True)
f=m.profile_file/'sample'
f.write_bytes(b'original')
sid='76561198000000001'
assert m.safe_backup_current(sid),list(m.events)[:2]
f.write_bytes(b'new')
assert m.restore_from_path({'steamid':sid},m.backup_path(sid))
assert f.read_bytes()==b'original'
assert any(x.read_bytes()==b'new' for x in (m.data_root/'SafetyBackups').rglob('sample'))
assert m.safe_backup_current(sid)
print('Backup, restore, safety, history OK')
for i in range(6):
 f.write_bytes(str(i).encode())
 assert m.safe_backup_current(sid)
assert len(m.regular(sid))==5
assert len(list((m.data_root/'Archive'/sid).glob('*/*/sample')))==3
assert len(m.safety_list())==1
mod.messagebox.ask=lambda *args:True
m.live=lambda:{'steamid':sid}
m.recover()
assert f.read_bytes()==b'new'
assert len(m.safety_list())==1 and (m.safety_list()[0][1]/'sample').read_bytes()==b'5'
m.recover()
assert f.read_bytes()==b'5'
assert len(m.safety_list())==1 and len(m.regular(sid))==5
print('Five regular + archive + 1 safety rotation OK')
m.selected_sid=sid
m.accounts=[{'steamid':sid,'persona':'test'}]
m.current_account=lambda:m.accounts[0]
mod.messagebox.ask=lambda *args:5 if args[2]=='choice' else True
m.manual_restore()
assert f.read_bytes()==b'new'
print('Restore picker safety option OK')
