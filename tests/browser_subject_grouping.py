# SPDX-License-Identifier: MIT
"""Subject-sensitive grouping through real Roundcube and Dovecot."""
import imaplib
from selenium.webdriver.common.by import By

def run_grouping(d, wait, base, username, password, ip, login, list_mode,
                 append, refresh, collapse, rid, row, rows, first, count):
    def js(script,*args):
        return d.execute_script(script,*args)
    def idle():
        return not js('return rcmail.busy')
    def groups():
        return js("""
            const out={};let root=null;
            for(const tr of rcmail.message_list.tbody.rows){
                const m=rcmail.message_list.rows[tr.uid];if(!m)continue;
                if(!m.depth) {root=String(tr.uid);out[root]=[];}
                if(root!==null)out[root].push(Number(tr.uid));
            }
            return out;
        """)
    def group(uid, members):
        return groups().get(str(uid)) == members
    def mailbox_uids(folder='INBOX'):
        with imaplib.IMAP4('127.0.0.1',ip) as imap:
            assert imap.login(username,password)[0]=='OK'
            assert imap.select(folder,readonly=True)[0]=='OK'
            return set(map(int,imap.uid('SEARCH',None,'ALL')[1][0].split()))
    def unseen():
        with imaplib.IMAP4('127.0.0.1',ip) as imap:
            assert imap.login(username,password)[0]=='OK'
            assert imap.select('INBOX',readonly=True)[0]=='OK'
            return set(map(int,imap.uid('SEARCH',None,'UNSEEN')[1][0].split()))
    def set_pref(key,value):
        d.get(base+'?_task=settings&_action=edit-prefs&_section=mailbox&_framed=1')
        field=wait.until(lambda b:b.find_element(By.ID,'_better_threads_'+key))
        js("arguments[0].value=arguments[1];arguments[0].dispatchEvent(new Event('change',{bubbles:true}))",field,value)
        js("rcmail.command('save')")
        wait.until(lambda b:idle())
        d.get(base+'?_task=mail')
        wait.until(lambda b:rows() and idle())
    def selection(uid, expected):
        collapse(uid)
        js('rcmail.command("select-none");rcmail.message_list.select(arguments[0])',uid)
        assert set(map(int,js('return rcmail.message_list.get_selection()')))==set(expected)
    def page(n):
        js('rcmail.list_page(arguments[0])',n)
        wait.until(lambda b:idle() and js('return rcmail.env.current_page')==n and rows())
    def assert_pages(expected):
        seen=[]
        roots=0
        for n in range(1,js('return rcmail.env.pagecount')+1):
            page(n)
            g=groups()
            roots+=len(g)
            for ids in g.values(): seen.extend(ids)
        assert len(seen)==len(set(seen)) and set(seen)==expected,(len(seen),len(set(seen)),len(expected))
        assert roots==js('return rcmail.env.messagecount'),(roots,js('return rcmail.env.messagecount'))
        page(1)
    # Several topics retain their ancestry. Include an independent message with
    # the identical subject, encoded UTF-8, forwarding prefixes and empty topics.
    root='<root@example.test>'
    append('agenda',root,-100,subject='Other agenda')       # 39
    append('agenda_reply',root+' <agenda@example.test>',-90,subject='Re: Other agenda') # 40
    append('return_topic',root+' <agenda@example.test> <agenda_reply@example.test>',-80) # 41
    append('independent',None,-70,subject='Thread test')     # 42
    append('forward',root+' <agenda@example.test> <agenda_reply@example.test>',-60,subject='Fwd: Other agenda') # 43
    append('utf',root,-50,subject='Résumé discussion')        # 44
    append('utf_reply',root+' <utf@example.test>',-40,subject='Re: Résumé discussion') # 45
    append('no_subject',root,-30,subject=None)              # 46
    append('no_subject_reply',root+' <no_subject@example.test>',-20,subject=None) # 47
    refresh()
    wait.until(lambda b:idle() and first()==rid(47))
    expected={'47':[47,46],'45':[45,44],'43':[43,40,39],'42':[42],'41':[41,2,1]}
    actual=groups()
    assert all(actual.get(k)==v for k,v in expected.items()),actual
    assert js('return [rcmail.env.messagecount,rcmail.env.pagecount]')==[41,5]
    for uid,n in [(47,2),(45,2),(43,3),(41,2)]:
        collapse(uid)
        assert count(uid)==str(n),(uid,count(uid))
    assert 'thread' not in row(42).get_attribute('class').split()
    print('PASS mixed subject separation, encoded and empty subjects, independent identical subject, exact counts',flush=True)
    assert_pages(mailbox_uids())
    print('PASS all five pages: every message exactly once, correct number of groups',flush=True)
    list_mode('threads','date')
    assert_pages(mailbox_uids())
    # With the older sent timestamps, standalone recent messages should be
    # first in sent-date sort instead of the newly arrived older-date topics.
    assert first()==rid(38),groups()
    list_mode('threads','arrival')
    wait.until(lambda b:idle() and first()==rid(47))
    print('PASS sent-date and arrival-date thread indexes',flush=True)
    # Both saved options must govern actual native storage, not the row CSS.
    set_pref('grouping','reference')
    wait.until(lambda b:idle() and group(47,[47,46,45,44,43,41,40,39,2,1]))
    assert js('return [rcmail.env.messagecount,rcmail.env.pagecount]')==[38,4]
    set_pref('grouping','subject')
    wait.until(lambda b:idle() and group(43,[43,40,39]) and group(41,[41,2,1]))
    assert js('return [rcmail.env.messagecount,rcmail.env.pagecount]')==[41,5]
    set_pref('order','oldest')
    wait.until(lambda b:idle() and js('return rcmail.env.better_threads_newest') is False)
    assert set(groups().get('39',[]))=={39,40,43} and set(groups().get('1',[]))=={1,2,41},groups()
    set_pref('order','newest')
    wait.until(lambda b:idle() and group(43,[43,40,39]))
    d.delete_all_cookies()
    login()
    wait.until(lambda b:idle() and group(43,[43,40,39]) and group(41,[41,2,1]))
    print('PASS native/reference mode, both message orders and persistence after fresh login',flush=True)
    # Search uses the same partition, not the old full reference group.
    js("rcmail.qsearch('New Sender')")
    wait.until(lambda b:idle() and js('return !!rcmail.env.search_request') and rows())
    search=groups()
    assert sorted(sorted(x) for x in search.values())==[[39,40,43],[41],[42],[44,45],[46,47]],search
    js("rcmail.command('reset-search')")
    wait.until(lambda b:idle() and group(43,[43,40,39]))
    d.set_window_size(390,844)
    wait.until(lambda b:rows())
    assert js('return document.documentElement.scrollWidth <= innerWidth+2')
    d.set_window_size(1280,900)
    d.get(base+'?_task=mail')
    wait.until(lambda b:idle() and b.find_element(By.ID,'listmenulink').is_displayed() and group(43,[43,40,39]))
    print('PASS search partition and mobile width',flush=True)
    # Mark the whole changed-topic group read and verify exact IMAP flags.
    selection(43,[43,40,39])
    before=unseen()
    js("rcmail.mark_message('read')")
    wait.until(lambda b:idle() and unseen()==before-{39,40,43})
    assert {2,41,44,45,46,47} <= unseen()
    js("rcmail.command('select-none')")
    # Archive the same group via the real installed archive plugin.
    selection(43,[43,40,39])
    before=mailbox_uids()
    js("rcmail_archive()")
    wait.until(lambda b:idle() and mailbox_uids()==before-{39,40,43} and group(41,[41,2,1]))
    assert len(mailbox_uids('Archive'))==3
    assert 42 in mailbox_uids()
    print('PASS exact topic selection, mark and archive; independent subjects unchanged',flush=True)
    # Remove another group and then a single row of the original conversation.
    selection(45,[45,44])
    before=mailbox_uids()
    js("rcmail.move_messages('Trash')")
    wait.until(lambda b:idle() and mailbox_uids()==before-{44,45} and group(41,[41,2,1]))
    assert len(mailbox_uids('Trash'))==2
    selection(47,[47,46])
    before=mailbox_uids()
    js("rcmail.permanently_remove_messages()")
    wait.until(lambda b:idle() and mailbox_uids()==before-{46,47} and group(41,[41,2,1]))
    assert 42 in mailbox_uids()
    # Folder locality: Sent has a related message with the same subject,
    # but is still a separate mailbox and cannot enter an Inbox conversation.
    js("rcmail.list_mailbox('Sent')")
    wait.until(lambda b:idle() and js("return rcmail.env.mailbox")=='Sent' and rows())
    assert js('return rcmail.env.messagecount')==1
    js("rcmail.list_mailbox('INBOX')")
    wait.until(lambda b:idle() and js("return rcmail.env.mailbox")=='INBOX' and group(41,[41,2,1]))
    # Select all on a page: each visible or collapsed group contributes exactly
    # its own members. Global select-all must retain the native all-mode marker.
    js("rcmail.command('select-all','page')")
    expected_page={u for a in groups().values() for u in a}
    assert set(map(int,js('return rcmail.message_list.get_selection()')))==expected_page
    js("rcmail.command('select-all')")
    assert js('return rcmail.select_all_mode') is True
    js("rcmail.command('select-none')")
    assert_pages(mailbox_uids())
    list_mode('list','arrival')
    assert js('return rcmail.env.messagecount')==len(mailbox_uids())
    print('PASS move, permanent delete, select-all, pagination after mutation and ordinary list',flush=True)
