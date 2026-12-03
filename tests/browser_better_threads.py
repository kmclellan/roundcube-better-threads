# SPDX-License-Identifier: MIT
"""Real Firefox integration of thread summary against isolated synthetic IMAP."""
import base64
import email.message
import email.utils
import imaplib
import os
import time
from urllib.parse import urlsplit
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait

ROWS='#messagelist tr[id^=rcmrow]'
def run_browser(kit, base, username, password, scratch, ip, expand_unread=False, oldest=False, grouping=False):
    assert urlsplit(base).hostname=='127.0.0.1'
    kit=kit.resolve(strict=True)
    home=scratch/'browser-home'
    home.mkdir(mode=0o700)
    env=dict(os.environ,HOME=str(home),LD_LIBRARY_PATH=str(kit/'firefox'))
    opts=Options()
    opts.binary_location=str(kit/'firefox/firefox')
    opts.add_argument('-headless')
    for key,value in [('app.update.enabled',False),('datareporting.healthreport.uploadEnabled',False),('network.proxy.type',0)]:
        opts.set_preference(key,value)
    service=Service(executable_path=str(kit/'bin/geckodriver'),env=env,log_output=os.devnull)
    with webdriver.Firefox(options=opts,service=service) as d:
        d.set_window_size(1280,900)
        wait=WebDriverWait(d,12)
        def login():
            d.get(base)
            wait.until(lambda b:b.find_element(By.NAME,'_user').is_displayed())
            d.find_element(By.NAME,'_user').send_keys(username)
            d.find_element(By.NAME,'_pass').send_keys(password)
            d.find_element(By.CSS_SELECTOR,'button[type=submit],input[type=submit]').click()
            wait.until(lambda b:b.find_elements(By.CSS_SELECTOR,ROWS))
        def rows():
            return d.find_elements(By.CSS_SELECTOR,ROWS)
        def rid(uid):
            return 'rcmrow'+base64.b64encode(str(uid).encode()).decode().rstrip('=')
        def row(uid):
            return d.find_element(By.ID,rid(uid))
        def first():
            items=rows(); return items[0].get_attribute('id') if items else None
        def summary(uid):
            return row(uid).find_element(By.CSS_SELECTOR,'.bt-summary')
        def count(uid):
            return summary(uid).find_element(By.CSS_SELECTOR,'.bt-unread-count').get_attribute('textContent')
        def original(uid):
            return row(uid).find_element(By.CSS_SELECTOR,'.bt-original')
        def date_text(uid):
            return original(uid).get_attribute('textContent')
        def latest(uid):
            return summary(uid).get_attribute('textContent').rsplit(' ',1)[0] if summary(uid).find_elements(By.CSS_SELECTOR,'.bt-unread-count') else summary(uid).get_attribute('textContent')
        def list_mode(mode,sort):
            d.find_element(By.ID,'listmenulink').click()
            wait.until(lambda b:next((x for x in b.find_elements(By.CSS_SELECTOR,'select[name=mode]') if x.is_displayed()),False))
            for name,value in [('mode',mode),('sort_col',sort),('sort_ord','DESC')]:
                el=next(x for x in d.find_elements(By.CSS_SELECTOR,f'select[name={name}]') if x.is_displayed())
                d.execute_script("arguments[0].value=arguments[1];arguments[0].dispatchEvent(new Event('change',{bubbles:true}))",el,value)
            next(x for x in d.find_elements(By.CSS_SELECTOR,'.ui-dialog-buttonpane button, .modal-footer button') if x.is_displayed() and x.text.strip().lower() in ('save','ok')).click()
            wait.until(lambda b:b.execute_script("return rcmail.env.threading === arguments[0] && rcmail.env.sort_col === arguments[1] && !rcmail.busy",mode=='threads',sort))
        def append(mid,refs,offset,subject='Re: Thread test'):
            msg=email.message.EmailMessage()
            msg['From']='New Sender <sender@example.test>'
            msg['To']='Fixture <fixture@example.test>'
            if subject is not None:
                msg['Subject']=subject
            msg['Date']=email.utils.formatdate(time.time()-3600)
            msg['Message-ID']=f'<{mid}@example.test>'
            if refs:
                msg['References']=refs
                msg['In-Reply-To']=refs.split()[-1]
            msg.set_content('Synthetic fixture.')
            with imaplib.IMAP4('127.0.0.1',ip) as imap:
                assert imap.login(username,password)[0]=='OK'
                assert imap.append('INBOX',None,imaplib.Time2Internaldate(time.time()+offset),msg.as_bytes())[0]=='OK'
        def refresh():
            wait.until(lambda b:not b.execute_script('return rcmail.busy'))
            d.execute_script('rcmail.refresh()')
        def unhover():
            ActionChains(d).move_to_element(d.find_element(By.ID,'listmenulink')).perform()
        def collapse(uid=1):
            if row(uid).get_attribute('class').split().count('expanded'):
                row(uid).find_element(By.CSS_SELECTOR,'td.threads div[id^=rcmexpando]').click()
            unhover()
            wait.until(lambda b:b.execute_script("return !rcmail.message_list.rows[arguments[1]].expanded && getComputedStyle(arguments[0]).display !== 'none'",summary(uid),uid))
        login()
        list_mode('threads','arrival')
        print('Initial rows:',[x.get_attribute('id') for x in rows()], 'env',d.execute_script('return [rcmail.env.sort_col,rcmail.env.threading,rcmail.env.current_page,rcmail.env.pagecount]'),flush=True)
        wait.until(lambda b:first()==rid(38))
        assert not d.find_elements(By.ID,rid(1))
        if grouping:
            from browser_subject_grouping import run_grouping
            run_grouping(d, wait, base, username, password, ip, login, list_mode,
                         append, refresh, collapse, rid, row, rows, first, count)
            return
        append('newreply','<root@example.test> <reply@example.test>',-120)
        refresh()
        if not oldest:
            def group_order(uid, expected):
                return d.execute_script("""
                    const a=Array.from(rcmail.message_list.tbody.rows);
                    const i=a.findIndex(r=>String(r.uid)===String(arguments[0]));
                    if(i<0)return [];
                    const out=[Number(a[i].uid)];
                    for(let j=i+1;j<a.length;j++){
                        const r=rcmail.message_list.rows[a[j].uid];
                        if(!r || !r.depth)break;
                        out.push(Number(r.uid));
                    }
                    return out;
                """,uid)==expected
            def visible(uid):
                return row(uid).is_displayed()
            def expand(uid):
                if not d.execute_script('return rcmail.message_list.rows[arguments[0]].expanded',uid):
                    row(uid).find_element(By.CSS_SELECTOR,'td.threads div[id^=rcmexpando]').click()
                unhover()
            def colors(uid):
                return d.execute_script("""
                    const r=arguments[0];
                    return [getComputedStyle(r.querySelector('span.fromto .rcmContactAddress')).color,
                            getComputedStyle(r.querySelector('span.subject a > span')).color];
                """,row(uid))
            def set_order(value):
                # Use the actual settings form and CSRF-protected normal save.
                d.get(base+'?_task=settings&_action=edit-prefs&_section=mailbox&_framed=1')
                field=wait.until(lambda b:b.find_element(By.ID,'_better_threads_order'))
                d.execute_script("arguments[0].value=arguments[1];arguments[0].dispatchEvent(new Event('change',{bubbles:true}))",field,value)
                d.execute_script("rcmail.command('save')")
                wait.until(lambda b:b.execute_script("return !rcmail.busy"))
                d.get(base+'?_task=mail')
                wait.until(lambda b:rows() and b.execute_script("return rcmail.env.better_threads_newest === arguments[0] && !rcmail.busy",value=='newest'))
            def inbox_uids():
                with imaplib.IMAP4('127.0.0.1',ip) as imap:
                    assert imap.login(username,password)[0]=='OK'
                    assert imap.select('INBOX')[0]=='OK'
                    return set(map(int,imap.uid('SEARCH',None,'ALL')[1][0].split()))
            wait.until(lambda b:first()==rid(39) and group_order(39,[39,2,1]))
            if expand_unread:
                wait.until(lambda b:visible(1) and b.execute_script('return rcmail.env.autoexpand_threads === 2 && rcmail.message_list.rows[39].expanded'))
            else:
                assert not visible(1)
            collapse(39)
            assert count(39)=='2' and latest(39)==date_text(39)
            assert not visible(2) and not visible(1)
            assert colors(39)==['rgb(0, 71, 179)']*2,colors(39)
            assert all(c != 'rgb(0, 71, 179)' for c in colors(38)),colors(38)
            expand(39)
            wait.until(lambda b:visible(1) and visible(2))
            assert group_order(39,[39,2,1])
            assert not summary(39).is_displayed()
            assert colors(1)==['rgb(0, 71, 179)']*2,colors(1)
            assert colors(2)==['rgb(0, 71, 179)']*2,colors(2)
            assert all(c != 'rgb(0, 71, 179)' for c in colors(38)),colors(38)
            # Toggle dark-mode class and verify a readable light-blue palette.
            d.execute_script("document.documentElement.classList.add('dark-mode')")
            assert colors(39)==['rgb(184, 213, 255)']*2,colors(39)
            assert all(c != 'rgb(184, 213, 255)' for c in colors(38)),colors(38)
            d.execute_script("document.documentElement.classList.remove('dark-mode')")
            print('PASS newest-first root/expanded order, unread count, conversation-only light/dark palette',flush=True)
            if expand_unread:
                d.delete_all_cookies()
                login()
                wait.until(lambda b:first()==rid(39) and visible(1) and group_order(39,[39,2,1]))
                collapse(39)
                assert count(39)=='2'
                print('PASS native unread auto-expansion and fresh login in newest-first mode',flush=True)
                return
            append('secondreply','<root@example.test>',-30)
            refresh()
            wait.until(lambda b:first()==rid(40) and group_order(40,[40,39,2,1]))
            collapse(40)
            assert count(40)=='3'
            expand(40)
            wait.until(lambda b:visible(1))
            before=inbox_uids()
            # Move the displayed latest message alone, while expanded.
            d.execute_script("rcmail.move_messages('Trash',null,[40])")
            wait.until(lambda b:not b.execute_script('return rcmail.busy') and first()==rid(39) and group_order(39,[39,2,1]))
            assert inbox_uids()==before-{40}
            collapse(39)
            assert count(39)=='2'
            print('PASS moving newest root keeps remaining conversation and exact mailbox UIDs',flush=True)
            # A competing conversation should retain its own group and rise above.
            append('otherreply','<flag@example.test>',-1,subject='Re: Flagged test')
            refresh()
            wait.until(lambda b:first()==rid(41) and group_order(41,[41,3]))
            assert group_order(39,[39,2,1])
            collapse(41)
            assert count(41)=='2'
            expand(41)
            wait.until(lambda b:visible(3))
            assert colors(3)!=['rgb(0, 71, 179)']*2
            # The original tree is a real saved preference, not an ephemeral switch.
            set_order('oldest')
            wait.until(lambda b:first()==rid(3) and group_order(3,[3,41]) and group_order(1,[1,2,39]))
            set_order('newest')
            wait.until(lambda b:first()==rid(41) and group_order(41,[41,3]))
            d.delete_all_cookies()
            login()
            wait.until(lambda b:first()==rid(41) and group_order(41,[41,3]))
            print('PASS old/new order preference, competing threads and fresh login',flush=True)
            d.execute_script("rcmail.qsearch('New Sender')")
            wait.until(lambda b:b.execute_script('return !!rcmail.env.search_request && !rcmail.busy') and rows())
            assert not d.find_elements(By.CSS_SELECTOR,'.bt-original,.bt-summary')
            d.execute_script("rcmail.command('reset-search')")
            wait.until(lambda b:first()==rid(41) and group_order(41,[41,3]))
            d.set_window_size(390,844)
            wait.until(lambda b:rows())
            assert d.execute_script('return document.documentElement.scrollWidth <= innerWidth+2')
            d.set_window_size(1280,900)
            d.get(base+'?_task=mail')
            wait.until(lambda b:rows())
            list_mode('list','arrival')
            wait.until(lambda b:not b.find_elements(By.CSS_SELECTOR,'.bt-summary,.bt-original'))
            assert first()==rid(41)
            assert all(c != 'rgb(0, 71, 179)' for c in colors(41)),colors(41)
            print('PASS search fallback, mobile layout and non-thread list',flush=True)
            list_mode('threads','arrival')
            wait.until(lambda b:first()==rid(41) and group_order(41,[41,3]))
            collapse(41)
            # Selection of a collapsed thread still means all its messages;
            # selection of an expanded individual row means that message.
            d.execute_script("rcmail.message_list.select(41)")
            assert set(map(int,d.execute_script("return rcmail.message_list.get_selection()")))=={41,3}
            d.execute_script("rcmail.message_list.clear_selection()")
            expand(41)
            wait.until(lambda b:visible(3))
            d.execute_script("rcmail.message_list.select(41)")
            assert list(map(int,d.execute_script("return rcmail.message_list.get_selection()")))==[41]
            d.execute_script("rcmail.message_list.clear_selection()")
            # Exercise real native mark actions, not merely the DOM flags.
            d.execute_script("rcmail.mark_message('read',2)")
            wait.until(lambda b:count(39)=='1')
            d.execute_script("rcmail.mark_message('unread',2)")
            wait.until(lambda b:count(39)=='2')
            # Delete the latest row in the expanded thread. The native tree
            # may have a different root after deletion; the full page reload
            # must reconcile it and retain every unrelated message.
            before=inbox_uids()
            d.execute_script("rcmail.message_list.select(41); rcmail.permanently_remove_messages()")
            wait.until(lambda b:not b.execute_script('return rcmail.busy') and first()==rid(39) and group_order(39,[39,2,1]))
            assert inbox_uids()==before-{41}
            assert not d.find_elements(By.ID,rid(41))
            assert all(c != 'rgb(0, 71, 179)' for c in colors(38)),colors(38)
            print('PASS exact selection semantics, native read/unread and permanent deletion',flush=True)
            return
        wait.until(lambda b:first()==rid(1) and row(39))
        if expand_unread:
            wait.until(lambda b:b.execute_script('return rcmail.env.autoexpand_threads === 2 && rcmail.message_list.rows[1].expanded') and row(39).is_displayed())
            assert not summary(1).is_displayed()
            collapse()
            assert count(1)=='2' and latest(1)==date_text(39)
            assert not row(39).is_displayed()
            d.delete_all_cookies()
            login()
            wait.until(lambda b:first()==rid(1) and row(39).is_displayed() and b.execute_script('return rcmail.message_list.rows[1].expanded'))
            assert not summary(1).is_displayed()
            collapse()
            assert count(1)=='2' and latest(1)==date_text(39)
            print('PASS native unread expansion, manual collapse summary and fresh login',flush=True)
            return
        wait.until(lambda b:summary(1).is_displayed())
        assert count(1)=='2', count(1)
        assert latest(1)==date_text(39), (latest(1),date_text(39))
        assert not original(1).is_displayed() and not row(39).is_displayed()
        weights=d.execute_script("const r=arguments[0]; return [getComputedStyle(r.querySelector('span.fromto')).fontWeight,getComputedStyle(r.querySelector('span.subject a')).fontWeight]",row(1))
        assert weights==['700','700'],weights
        print('PASS automatic refresh, old thread promotion, latest arrival date, bold root, unread count',d.execute_script('return rcmail.env.skin || document.documentElement.className'),flush=True)
        row(1).find_element(By.CSS_SELECTOR,'td.threads div[id^=rcmexpando]').click()
        unhover()
        wait.until(lambda b:row(39).is_displayed() and b.execute_script("return getComputedStyle(arguments[0]).display !== 'none'",original(1)))
        assert not summary(1).is_displayed()
        collapse()
        append('secondreply','<root@example.test>',-30)
        refresh()
        wait.until(lambda b:row(40))
        collapse()
        wait.until(lambda b:count(1)=='3' and latest(1)==date_text(40))
        with imaplib.IMAP4('127.0.0.1',ip) as imap:
            assert imap.login(username,password)[0]=='OK'
            assert imap.select('INBOX')[0]=='OK'
            assert imap.uid('STORE','39','+FLAGS.SILENT','(\\Seen)')[0]=='OK'
        refresh()
        wait.until(lambda b:count(1)=='2')
        with imaplib.IMAP4('127.0.0.1',ip) as imap:
            assert imap.login(username,password)[0]=='OK'
            assert imap.select('INBOX')[0]=='OK'
            assert imap.uid('MOVE','40','Trash')[0]=='OK'
        refresh()
        wait.until(lambda b:not b.find_elements(By.ID,rid(40)))
        collapse()
        wait.until(lambda b:count(1)=='1' and latest(1)==date_text(39))
        print('PASS expand/collapse, second reply, read-state change, removal recomputation',flush=True)
        d.set_window_size(390,844)
        wait.until(lambda b:b.execute_script("return getComputedStyle(arguments[0]).display !== 'none'",summary(1)))
        assert d.execute_script('return document.documentElement.scrollWidth <= innerWidth+2')
        print('PASS mobile width',flush=True)
        d.set_window_size(1280,900)
        d.get(base+'?_task=mail')
        wait.until(lambda b:b.find_element(By.ID,'listmenulink').is_displayed() and b.find_elements(By.CSS_SELECTOR,ROWS))
        list_mode('list','arrival')
        wait.until(lambda b:not b.find_elements(By.CSS_SELECTOR,'.bt-original'))
        assert first()==rid(39)
        list_mode('threads','arrival')
        wait.until(lambda b:first()==rid(1))
        d.delete_all_cookies()
        login()
        wait.until(lambda b:first()==rid(1) and summary(1).is_displayed())
        assert count(1)=='1'
        print('PASS plain-list isolation and persisted sort/thread mode after relogin',flush=True)
        with imaplib.IMAP4('127.0.0.1',ip) as imap:
            assert imap.login(username,password)[0]=='OK'
            assert imap.select('INBOX')[0]=='OK'
            assert imap.uid('STORE','39','-FLAGS.SILENT',r'(\Seen)')[0]=='OK'
        refresh()
        wait.until(lambda b:count(1)=='2')
        append('otherreply','<flag@example.test>',-1,subject='Re: Flagged test')
        refresh()
        wait.until(lambda b:first()==rid(3) and row(41))
        wait.until(lambda b:count(3)=='2' and count(1)=='2')
        assert latest(3)==date_text(41) and latest(1)==date_text(39)
        d.execute_script("rcmail.qsearch('New Sender')")
        wait.until(lambda b:b.execute_script('return !!rcmail.env.search_request && !rcmail.busy') and rows())
        assert not d.find_elements(By.CSS_SELECTOR,'.bt-original,.bt-summary')
        d.execute_script("rcmail.command('reset-search')")
        wait.until(lambda b:not b.execute_script('return !!rcmail.env.search_request || !!rcmail.busy') and rows())
        wait.until(lambda b:count(3)=='2')
        d.execute_script("rcmail.list_mailbox('Sent',1)")
        wait.until(lambda b:b.execute_script("return rcmail.env.mailbox === 'Sent' && !rcmail.busy") and rows())
        assert len(rows())==1 and not d.find_elements(By.CSS_SELECTOR,'.bt-summary')
        d.execute_script("rcmail.list_mailbox('INBOX',1)")
        wait.until(lambda b:first()==rid(3) and count(3)=='2')
        print('PASS branched and interleaved threads, mark unread, filtered search and folder isolation',flush=True)
