<?php
// SPDX-License-Identifier: MIT

require_once __DIR__ . '/subject_threads.php';

/**
 * The storage_init hook installs this connection before Roundcube connects.
 * All native list, count, search and action callers of UID THREAD then see
 * the same partition. Other IMAP commands are inherited unchanged.
 */
class better_threads_imap extends rcube_imap_generic
{
    public function thread($mailbox, $algorithm = 'REFERENCES', $criteria = '', $return_uid = false, $encoding = 'US-ASCII')
    {
        $native = parent::thread($mailbox, $algorithm, $criteria, $return_uid, $encoding);
        if ($native->is_error() || $native->is_empty() || !$return_uid
            || !in_array(strtoupper($algorithm), ['REFS', 'REFERENCES'], true)
            || !$this->getCapability('THREAD=ORDEREDSUBJECT') || !$this->getCapability('SORT')) {
            return $native;
        }

        // Constrain the subject and date requests to the reference snapshot.
        // New arrivals cannot enter just one half of the partition; an expunge
        // or concurrent mailbox reset may still invalidate it, so retry once.
        for ($attempt = 0; $attempt < 2; $attempt++) {
            $set = $native->get_compressed();
            if (!empty($set)) {
                // Avoid exceeding server command-line limits on large sparse
                // UID sets. In that case re-use the original criteria and
                // require exact membership before accepting either result.
                $pinned = strlen($set) <= 8192;
                $query = $pinned ? 'UID ' . $set : $criteria;
                $charset = $pinned ? 'US-ASCII' : $encoding;
                $subjects = parent::thread($mailbox, 'ORDEREDSUBJECT', $query, true, $charset);
                $result = better_threads_partition::intersect($native, $subjects, function () use ($mailbox, $query, $charset) {
                    return parent::sort($mailbox, 'DATE', $query, true, $charset);
                });
                if ($result !== null) {
                    return $result;
                }
            }

            if ($attempt === 0) {
                $native = parent::thread($mailbox, $algorithm, $criteria, true, $encoding);
                if ($native->is_error() || $native->is_empty()) {
                    return $native;
                }
            }
        }

        // Do not silently rejoin unrelated topics after a failed split. A
        // subsequent fresh list request can retry. Avoid private log content.
        $rcmail = rcmail::get_instance();
        if ($rcmail->output) {
            $rcmail->output->show_message('better_threads.grouping_failed', 'error');
        }
        return new rcube_result_thread($mailbox);
    }
}
