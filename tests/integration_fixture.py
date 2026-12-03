#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline acceptance using installed Debian Roundcube and an ephemeral rootless IMAP fixture.
No production config, databases, mail, listener ports, or credentials are used.
"""
import contextlib
import email.message
import email.utils
import imaplib
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import time

BASE = Path('/usr/share/roundcube')
PLUGIN = Path(__file__).resolve().parent.parent

def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]

@contextlib.contextmanager
def process(args, logfile):
    with logfile.open('wb') as log:
        child = subprocess.Popen(args, stdout=log, stderr=log)
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()

def ready(port, child):
    for _ in range(40):
        if child.poll() is not None:
            raise RuntimeError('Fixture process exited before listener readiness')
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=.2):
                return
        except OSError:
            time.sleep(.1)
    raise RuntimeError('Fixture listener unavailable')

def seed(imap, extended=False):
    epoch = time.time() - 600
    def add(folder, subject, sender, mid, parent=None, flags=None, offset=0):
        msg = email.message.EmailMessage()
        msg['From'] = f'{sender} <{sender.lower()}@example.test>'
        msg['To'] = 'Recipient <recipient@example.test>'
        msg['Subject'] = subject
        msg['Date'] = email.utils.formatdate(epoch + offset)
        msg['Message-ID'] = f'<{mid}@example.test>'
        if parent:
            msg['In-Reply-To'] = f'<{parent}@example.test>'
            msg['References'] = f'<{parent}@example.test>'
        msg.set_content('Synthetic acceptance message only.')
        assert imap.append(folder, flags, imaplib.Time2Internaldate(epoch + offset), msg.as_bytes())[0] == 'OK'
    assert imap.create('Sent')[0] == 'OK'
    assert imap.create('Trash')[0] == 'OK'
    assert imap.create('Archive')[0] == 'OK'
    add('INBOX','Thread test','Alice','root',flags=r'(\Seen)')
    add('INBOX','Re: Thread test','Bob','reply','root',offset=60)
    add('INBOX','Flagged test','Carol','flag',flags=r'(\Flagged)',offset=120)
    if extended:
        add('INBOX','Re: Thread test','Dora','reply2','reply',flags=r'(\Seen)',offset=180)
        add('INBOX','Long subject ' + 'for a message that should stay within the list ' * 10,
            'Erin','long',flags=r'(\Seen)',offset=240)
        add('INBOX','Re: Thread test','Frank','reply3','reply2',offset=300)
    add('Sent','Re: Thread test','Fixture','sent','root',flags=r'(\Seen)',offset=360)

def main(browser_kit, skin_dir=None, expand_unread=False, oldest=False, grouping=False, cached=False):
    if os.getuid() == 0:
        raise SystemExit('Run only as a non-root fixture user')
    os.umask(0o077)
    uid, gid = os.getuid(), os.getgid()
    import pwd, grp
    account, group = pwd.getpwuid(uid).pw_name, grp.getgrgid(gid).gr_name
    # A clean fixture under private temporary storage. Never load /etc/dovecot/dovecot.conf.
    with tempfile.TemporaryDirectory(prefix='better-threads-') as tmp:
        p = Path(tmp)
        for d in ['run','state','mail/cur','mail/new','mail/tmp','web/config','web/logs','web/temp','web/skins','web/sessions','web/public_html/program','web/public_html/plugins']:
            (p/d).mkdir(parents=True,exist_ok=True)
        ip, wp = free_port(), free_port()
        while wp == ip:
            wp = free_port()
        password = secrets.token_urlsafe(24)
        username = 'fixture@example.test'
        (p/'users').write_text(f'{username}:{{PLAIN}}{password}\n')
        (p/'dovecot.conf').write_text(f'''dovecot_config_version = 2.4.0
dovecot_storage_version = 2.4.0
base_dir = {p}/run
state_dir = {p}/state
instance_name = better-threads-fixture
log_path = {p}/dovecot.log
protocols = imap
listen = 127.0.0.1
ssl = no
auth_allow_cleartext = yes
default_internal_user = {account}
default_login_user = {account}
default_internal_group = {group}
mail_uid = {uid}
mail_gid = {gid}
mail_home = {p}
mail_driver = maildir
mail_path = {p}/mail
first_valid_uid = {uid}
passdb passwd-file {{
  passwd_file_path = {p}/users
}}
userdb static {{
  fields {{
    uid = {uid}
    gid = {gid}
    home = {p}
  }}
}}
service anvil {{
  chroot =
}}
service imap-login {{
  chroot =
  inet_listener imap {{
    port = {ip}
  }}
  inet_listener imaps {{
    port = 0
  }}
}}
''')
        web = p/'web'
        for name in ['program','SQL']:
            (web/name).symlink_to(BASE/name)
        (web/'plugins').mkdir()
        for name in ('jqueryui','filesystem_attachments','archive'):
            (web/'plugins'/name).symlink_to(BASE/'plugins'/name)
        (web/'plugins/better_threads').symlink_to(PLUGIN)
        for name in ('elastic','larry','classic'):
            (web/'skins'/name).symlink_to(BASE/'skins'/name)
        if skin_dir:
            (web/'skins/childtest').symlink_to(skin_dir.resolve(strict=True))
        (web/'config/defaults.inc.php').symlink_to('/etc/roundcube/defaults.inc.php')
        with sqlite3.connect(web/'fixture.sqlite') as db:
            db.executescript((BASE/'SQL/sqlite.initial.sql').read_text())
        (web/'config/config.inc.php').write_text(f'''<?php
$config['db_dsnw'] = 'sqlite:///' . RCUBE_INSTALL_PATH . 'fixture.sqlite?mode=0640';
$config['skin'] = '{"childtest" if skin_dir else "elastic"}';
$config['autoexpand_threads'] = {2 if expand_unread else 0};
$config['mail_pagesize'] = 10;
$config['plugins'] = ['archive', 'better_threads'];
$config['archive_mbox'] = 'Archive';
{chr(36)+"config['imap_cache'] = 'db'; "+chr(36)+"config['messages_cache'] = true;" if cached else ''}
$config['better_threads_blue_text'] = true;
{chr(36)+"config['better_threads_order'] = 'oldest';" if oldest else ''}
$config['imap_host'] = '127.0.0.1:{ip}';
$config['smtp_host'] = '127.0.0.1:1';
$config['session_storage'] = 'php';
$config['log_dir'] = RCUBE_INSTALL_PATH . 'logs/';
$config['temp_dir'] = RCUBE_INSTALL_PATH . 'temp/';
''')
        (web/'public_html/skins').symlink_to('../skins')
        (web/'public_html/plugins/jqueryui').symlink_to('../../plugins/jqueryui')
        (web/'public_html/plugins/better_threads').symlink_to('../../plugins/better_threads')
        (web/'public_html/plugins/archive').symlink_to('../../plugins/archive')
        for name in ('js','resources'):
            (web/'public_html/program'/name).symlink_to('../../program/'+name)
        (web/'public_html/index.php').write_text("""<?php
define('INSTALL_PATH', dirname(__DIR__) . '/');
define('RCMAIL_CONFIG_DIR', INSTALL_PATH . 'config');
require '/usr/share/roundcube/index.php';
""")
        subprocess.run(['/usr/bin/doveconf','-c',str(p/'dovecot.conf'),'-n'],check=True,stdout=subprocess.DEVNULL)
        with process(['/usr/sbin/dovecot','-F','-c',str(p/'dovecot.conf')],p/'dovecot-console.log') as dove:
            ready(ip,dove)
            with imaplib.IMAP4('127.0.0.1',ip) as imap:
                assert imap.login(username,password)[0]=='OK'
                assert b'THREAD=REFERENCES' in imap.capability()[1][0]
                seed(imap, extended=False)
                print('Capabilities:', imap.capability()[1][0].decode())
                def append_message(subject, mid, offset, refs=None, delayed=False):
                    msg=email.message.EmailMessage()
                    msg['From']='Sender <sender@example.test>'
                    msg['To']='Fixture <fixture@example.test>'
                    msg['Subject']=subject
                    msg['Date']=email.utils.formatdate(time.time() + (-3600 if delayed else offset))
                    msg['Message-ID']=f'<{mid}@example.test>'
                    if refs:
                        msg['References']=refs
                        msg['In-Reply-To']=refs.split()[-1]
                    msg.set_content('Synthetic fixture.')
                    assert imap.append('INBOX', None, imaplib.Time2Internaldate(time.time()+offset),msg.as_bytes())[0]=='OK'
                for j in range(35):
                    append_message(f'Unrelated {j}',f'other{j}',-200+j)
                assert imap.select('INBOX')[0]=='OK'
                print('Initial IMAP REFS:', imap.uid('THREAD','REFS','UTF-8','ALL')[1])
            with process(['php','-d',f'session.save_path={web}/sessions','-S',f'127.0.0.1:{wp}','-t',str(web/'public_html')],p/'php.log') as php:
                ready(wp,php)
                if browser_kit:
                    from browser_better_threads import run_browser
                    try:
                        run_browser(browser_kit, f'http://127.0.0.1:{wp}/', username, password, p, ip, expand_unread=expand_unread, oldest=oldest, grouping=grouping)
                    except Exception:
                        for path in [p/'php.log', *list((web/'logs').glob('*'))]:
                            if path.is_file():
                                for line in path.read_text(errors='replace').splitlines()[-50:]:
                                    if any(x in line.lower() for x in ['fatal','warning','error','exception']):
                                        print('FIXTURE',line.replace(password,'[redacted]')[:500],flush=True)
                        raise
                    return
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser-kit', type=Path, required=True)
    parser.add_argument('--skin-dir', type=Path)
    parser.add_argument('--expand-unread', action='store_true', help='Test native automatic unread-thread expansion')
    parser.add_argument('--oldest', action='store_true', help='Run the original reply-tree regression')
    parser.add_argument('--grouping', action='store_true', help='Test subject-sensitive grouping and mailbox actions')
    parser.add_argument('--cached', action='store_true', help='Start with native persisted caches enabled')
    args=parser.parse_args()
    main(args.browser_kit,args.skin_dir,args.expand_unread,args.oldest,args.grouping,args.cached)
