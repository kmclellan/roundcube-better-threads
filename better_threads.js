// SPDX-License-Identifier: MIT
(function () {
    'use strict';

    if (!window.rcmail) return;

    // Advertise support before init: the initial list request can be issued
    // during core initialization. Older cached scripts omit this marker and
    // receive the original native tree until the page is reloaded.
    for (const action of ['list', 'refresh', 'check-recent', 'move', 'delete',
        'mark', 'plugin.move2archive']) {
        rcmail.addEventListener('request' + action, function (data) {
            data._bt_view = '2';
            return data;
        });
    }

    rcmail.addEventListener('init', function () {
        if (rcmail.task !== 'mail' || !rcmail.message_list) return;

        let tbody = null;
        let observer = null;
        let pending = false;

        function clearSummary(row) {
            const old = row.querySelector('.bt-summary');
            if (old) old.remove();
            const original = row.querySelector('.bt-original');
            if (original) original.classList.remove('bt-has-summary');
            return original;
        }

        function finish(group) {
            if (!group || !group.valid || group.children === 0) return;
            const original = group.original;
            const summary = document.createElement('span');
            summary.className = 'bt-summary';
            summary.title = rcmail.get_label('better_threads.latest_activity');
            summary.textContent = group.latest.textContent;
            if (group.unread > 0) {
                const badge = document.createElement('span');
                badge.className = 'bt-unread-count';
                badge.textContent = String(group.unread);
                badge.title = rcmail.get_label('better_threads.unread_messages') + ': ' + group.unread;
                badge.setAttribute('aria-label', badge.title);
                summary.append(' ', badge);
            }
            original.after(summary);
            original.classList.add('bt-has-summary');
        }

        function render() {
            pending = false;
            const list = rcmail.message_list;
            if (!list || !list.tbody) return;
            if (tbody !== list.tbody) {
                if (observer) observer.disconnect();
                tbody = list.tbody;
                // Roundcube changes row classes on flag/expand operations and
                // inserts/removes rows on list refresh and move/delete. Ignore
                // changes made by our own date spans.
                observer = new MutationObserver(function (records) {
                    if (records.some(m => m.target === tbody ||
                        (m.type === 'attributes' && m.target.tagName === 'TR'))) {
                        schedule();
                    }
                });
                observer.observe(tbody, {childList: true, subtree: true, attributes: true, attributeFilter: ['class']});
            }

            let group = null;
            for (const row of tbody.rows) {
                const original = clearSummary(row);
                const state = list.rows[row.uid];
                if (!rcmail.env.threading || !state) {
                    finish(group);
                    group = null;
                    continue;
                }
                const epoch = original && Number(original.dataset.epoch);
                const valid = Boolean(original && Number.isSafeInteger(epoch) && epoch > 0);
                if (!state.depth) {
                    finish(group);
                    group = {
                        original, latest: original, epoch, valid,
                        unread: state.unread ? 1 : 0,
                        children: 0, folder: state.mbox,
                        seen: new Set([String(row.uid)])
                    };
                } else if (group) {
                    group.children++;
                    group.valid = group.valid && valid && group.folder === state.mbox &&
                        group.seen.has(String(state.parent_uid));
                    group.seen.add(String(row.uid));
                    if (valid && epoch > group.epoch) {
                        group.epoch = epoch;
                        group.latest = original;
                    }
                    if (state.unread) group.unread++;
                }
            }
            finish(group);
        }

        function schedule() {
            if (!pending) {
                pending = true;
                window.requestAnimationFrame(render);
            }
        }

        // Native optimistic removal assumes the original reply tree. Rebuild
        // the displayed page after successful or failed membership changes,
        // since the newest-first root may change (or a thread may split).
        // Never change the submitted UIDs or send an additional mail mutation.
        const active = () => rcmail.env.better_threads_newest && rcmail.env.threading
            && !rcmail.env.search_request
            && ['', 'date', 'arrival'].includes(rcmail.env.sort_col || '');
        const actions = ['move', 'delete', 'plugin.move2archive'];
        for (const action of actions) {
            rcmail.addEventListener('request' + action, function (data) {
                if (active() && data._unlock && data._from !== 'show') {
                    rcmail.set_busy(true, null, data._unlock);
                    if (action !== 'delete') data._refresh = 1;
                }
                return data;
            });
            rcmail.addEventListener('responseafter' + action, function () {
                // Move/archive can request native refresh directly. Delete
                // does not support that parameter.
                if (active() && !rcmail.busy) rcmail.refresh_list();
            });
        }
        let membershipMark = false;
        rcmail.addEventListener('requestmark', function (data) {
            membershipMark = active() && rcmail.env.skip_deleted
                && ['delete', 'undelete'].includes(data._flag);
            if (membershipMark && data._unlock) rcmail.set_busy(true, null, data._unlock);
            return data;
        });
        rcmail.addEventListener('responseaftermark', function () {
            if (membershipMark && active() && !rcmail.busy) rcmail.refresh_list();
            membershipMark = false;
        });

        rcmail.addEventListener('listupdate', schedule);
        schedule();
    });
}());
