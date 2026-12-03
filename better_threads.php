<?php
// SPDX-License-Identifier: MIT

/**
 * Show activity dates and unread counts for collapsed Roundcube threads.
 * Subject-sensitive conversation grouping and newest-first presentation.
 * Message identities, flags and stored reply headers are never changed.
 */
class better_threads extends rcube_plugin
{
    public $task = 'mail|settings';

    public function init()
    {
        $rcmail = rcmail::get_instance();
        $this->add_texts('localization', true);
        if ($rcmail->task === 'settings') {
            $this->add_hook('preferences_list', [$this, 'preferences_list']);
            $this->add_hook('preferences_save', [$this, 'preferences_save']);
            return;
        }

        $grouping = $rcmail->config->get('better_threads_grouping', 'subject') === 'reference'
            ? 'reference' : 'subject';
        // A stored search result belongs to the previous grouping; never
        // reuse it after an upgrade or a preference change.
        if (($_SESSION['better_threads_grouping'] ?? 'reference') !== $grouping) {
            unset($_SESSION['search'], $_SESSION['search_request'], $_SESSION['page']);
        }
        $_SESSION['better_threads_grouping'] = $grouping;
        if ($grouping === 'subject') {
            $this->add_hook('storage_init', [$this, 'storage_init']);
        }

        $this->add_hook('messages_list', [$this, 'message_dates']);
        $rcmail->output->set_env('better_threads_newest',
            $rcmail->config->get('better_threads_order', 'newest') !== 'oldest');
        $this->include_script('better_threads.js');
        $this->include_stylesheet('better_threads.css');
        if ($rcmail->config->get('better_threads_blue_text', false)) {
            $this->include_stylesheet('mailbox_blue.css');
        }
    }

    public function storage_init($options)
    {
        $rcmail = rcmail::get_instance();
        $storage = $rcmail->storage;
        // Use only the stock 1.6 IMAP driver, not another plugin's connection.
        if (($options['driver'] ?? '') !== 'imap' || !($storage instanceof rcube_imap)
            || get_class($storage->conn) !== rcube_imap_generic::class) {
            return $options;
        }
        require_once __DIR__ . '/subject_imap.php';
        $storage->conn = new better_threads_imap();
        // Native persisted thread/count caches do not include our grouping
        // mode in their keys. Disable them for this request, before
        // set_storage_prop() can initialize them. Nothing is persisted.
        $rcmail->config->set('imap_cache', false);
        $rcmail->config->set('messages_cache', false);
        return $options;
    }

    public function preferences_list($args)
    {
        $rcmail = rcmail::get_instance();
        if ($args['section'] !== 'mailbox' || empty($args['current'])) {
            return $args;
        }
        foreach ([
            'better_threads_order' => ['message_order', 'newest', 'oldest', 'newest_first', 'oldest_first'],
            'better_threads_grouping' => ['message_grouping', 'subject', 'reference', 'subject_sensitive', 'reference_only'],
        ] as $key => [$label, $default, $alternative, $default_label, $alternative_label]) {
            if (in_array($key, (array) $rcmail->config->get('dont_override'), true)) {
                continue;
            }
            $id = '_' . $key;
            $select = new html_select(['name' => $id, 'id' => $id, 'class' => 'custom-select']);
            $select->add($this->gettext($default_label), $default);
            $select->add($this->gettext($alternative_label), $alternative);
            $args['blocks']['main']['options'][$key] = [
                'title' => html::label($id, rcube::Q($this->gettext($label))),
                'content' => $select->show($rcmail->config->get($key, $default) === $alternative ? $alternative : $default),
            ];
        }
        return $args;
    }

    public function preferences_save($args)
    {
        if ($args['section'] !== 'mailbox') {
            return $args;
        }
        foreach ([
            'better_threads_order' => ['newest', 'oldest'],
            'better_threads_grouping' => ['subject', 'reference'],
        ] as $key => $choices) {
            if (isset($_POST['_' . $key])
                && !in_array($key, (array) rcmail::get_instance()->config->get('dont_override'), true)) {
                $value = rcube_utils::get_input_string('_' . $key, rcube_utils::INPUT_POST);
                if (in_array($value, $choices, true)) {
                    $args['prefs'][$key] = $value;
                }
            }
        }
        return $args;
    }

    // Each complete native thread becomes a flat, newest-first display group.
    // Work on cloned headers only; UIDs, flags, actual references and IMAP
    // membership are never modified. Native order remains available.
    public function newest_threads(array $headers, $sort): array
    {
        $result = [];
        $group = [];
        foreach ($headers as $header) {
            if (empty($header->depth) && $group) {
                array_push($result, ...$this->newest_group($group, $sort));
                $group = [];
            }
            $group[] = $header;
        }
        if ($group) {
            array_push($result, ...$this->newest_group($group, $sort));
        }
        return $result;
    }

    private function newest_group(array $group, $sort): array
    {
        $root = $group[0];
        if (count($group) < 2 || !empty($root->depth) || empty($root->has_children)) {
            return $group;
        }

        $seen = [];
        $dated = [];
        $unread = 0;
        $flagged = 0;
        foreach ($group as $i => $header) {
            $uid = $header->uid ?? null;
            $date = $sort === 'arrival' ? ($header->internaldate ?? '') : ($header->date ?? '');
            if (!is_numeric($uid) || (int) $uid <= 0 || isset($seen[$uid])
                || $header->folder !== $root->folder
                || ($i > 0 && !isset($seen[$header->parent_uid ?? 0]))
                || empty($date) || ($epoch = rcube_utils::strtotime($date)) <= 0) {
                return $group;
            }
            $seen[$uid] = true;
            $dated[] = ['header' => $header, 'epoch' => $epoch, 'uid' => (int) $uid];
            $unread += empty($header->flags['SEEN']) ? 1 : 0;
            $flagged += !empty($header->flags['FLAGGED']) ? 1 : 0;
        }
        if ($unread - (empty($root->flags['SEEN']) ? 1 : 0) !== (int) $root->unread_children
            || $flagged - (!empty($root->flags['FLAGGED']) ? 1 : 0) !== (int) $root->flagged_children) {
            return $group;
        }
        usort($dated, static fn($a, $b) => ($b['epoch'] <=> $a['epoch']) ?: ($b['uid'] <=> $a['uid']));
        $latest = $dated[0]['header'];
        $out = [];
        foreach ($dated as $i => $entry) {
            $header = clone $entry['header'];
            $header->depth = $i ? 1 : 0;
            $header->parent_uid = $i ? $latest->uid : 0;
            $header->has_children = !$i;
            $header->unread_children = $i ? 0 : $unread - (empty($header->flags['SEEN']) ? 1 : 0);
            $header->flagged_children = $i ? 0 : $flagged - (!empty($header->flags['FLAGGED']) ? 1 : 0);
            $out[] = $header;
        }
        return $out;
    }

    public function message_dates($args)
    {
        $rcmail = rcmail::get_instance();
        // Filtered searches can omit descendants. Never present their dates as
        // the activity of a complete conversation.
        if (!$rcmail->storage->get_threading() || $rcmail->storage->get_search_set()) {
            return $args;
        }

        $sort = $_SESSION['sort_col'] ?? $rcmail->config->get('message_sort_col');
        if (!in_array($sort, ['', 'date', 'arrival', null], true)) {
            return $args;
        }

        // Older open tabs must not receive the revised list structure.
        if (($_REQUEST['_bt_view'] ?? '') === '2'
            && $rcmail->config->get('better_threads_order', 'newest') !== 'oldest') {
            $args['messages'] = $this->newest_threads($args['messages'], $sort);
        }

        foreach ($args['messages'] as $header) {
            // Respect other plugins' date presentation.
            if (!is_object($header) || array_key_exists('date', (array) $header->list_cols)) {
                continue;
            }
            $date = $sort === 'arrival' ? $header->internaldate : $header->date;
            if (empty($date) || ($epoch = rcube_utils::strtotime($date)) <= 0) {
                continue;
            }
            $text = $rcmail->format_date($date);
            if ($text === '') {
                continue;
            }
            $header->list_cols['date'] = '<span class="bt-original" data-epoch="' . (int) $epoch . '">'
                . htmlspecialchars($text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8', false) . '</span>';
        }
        return $args;
    }
}
