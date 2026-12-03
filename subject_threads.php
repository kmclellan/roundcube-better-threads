<?php
// SPDX-License-Identifier: MIT

/**
 * Refine native reference threads by the server's RFC 5256 base-subject
 * partition. Never join two reference threads, fetch bodies or change UIDs.
 */
final class better_threads_partition
{
    /**
     * Return null on incomplete/inconsistent results (e.g. concurrent delivery).
     * The date-index callback is invoked only if a reference group was split.
     */
    public static function intersect(rcube_result_thread $references, rcube_result_thread $subjects, callable $date_index): ?rcube_result_thread
    {
        if ($references->is_error() || $subjects->is_error()
            || $references->get_parameters('MAILBOX') !== $subjects->get_parameters('MAILBOX')) {
            return null;
        }

        $reference_tree = $references->get_tree();
        $subject_tree = $subjects->get_tree();
        $subject_ids = self::membership($subject_tree, $subjects);
        $reference_ids = self::membership($reference_tree, $references);
        if ($subject_ids === null || $reference_ids === null
            || count($subject_ids) !== count($reference_ids)
            || array_diff_key($subject_ids, $reference_ids)) {
            return null;
        }

        $groups = [];
        $split = false;
        foreach ($reference_tree as $uid => $children) {
            $parts = [];
            $parents = [];
            self::project([$uid => $children], $subject_ids, $parts, $parents);
            $split = $split || count($parts) > 1;
            foreach ($parts as $part) {
                $groups[] = $part;
            }
        }

        // Preserve the original native result exactly in the common case.
        if (!$split) {
            return $references;
        }

        // REF(S) is returned ascending by activity (latest sent date). Splitting
        // a group changes that key. Obtain a complete native date index before
        // Roundcube sorts/paginates; ARRIVAL and other explicit sorts are still
        // applied by Roundcube's ordinary sort_threads().
        $index = $date_index();
        if (!$index instanceof rcube_result_index || $index->is_error()
            || $index->get_parameters('MAILBOX') !== $references->get_parameters('MAILBOX')) {
            return null;
        }
        $ordered = $index->get();
        $rank = array_flip($ordered);
        if (count($ordered) !== count($reference_ids) || count($rank) !== count($reference_ids)
            || array_diff_key($rank, $reference_ids)) {
            return null;
        }
        foreach ($groups as &$group) {
            $group['rank'] = max(array_map(static fn($uid) => $rank[$uid], $group['uids']));
        }
        unset($group);
        usort($groups, static fn($a, $b) => $a['rank'] <=> $b['rank']);
        $response = '* THREAD ';
        $expected = [];
        foreach ($groups as $group) {
            $response .= self::serialize_node($group['root'], $group['children']);
            foreach ($group['uids'] as $uid) {
                $expected[$uid] = $group['root'];
            }
        }
        $result = new rcube_result_thread($references->get_parameters('MAILBOX'), $response);
        // Validate our encoding against the same parser used by Roundcube.
        $actual = self::membership($result->get_tree(), $result);
        if ($actual === null || count($actual) !== count($reference_ids)
            || array_diff_assoc($actual, $expected) || $result->count() !== count($groups)) {
            return null;
        }
        return $result;
    }

    private static function membership(array $tree, rcube_result_thread $result): ?array
    {
        $ids = [];
        foreach ($tree as $root => $children) {
            if (!self::collect([$root => $children], $root, $ids)) {
                return null;
            }
        }
        return count($tree) === $result->count() && count($ids) === $result->count_messages()
            ? $ids : null;
    }

    private static function collect(array $tree, $root, array &$ids): bool
    {
        foreach ($tree as $uid => $children) {
            if (!is_int($uid) || $uid < 1 || isset($ids[$uid]) || !is_array($children)) {
                return false;
            }
            $ids[$uid] = $root;
            if (!self::collect($children, $root, $ids)) {
                return false;
            }
        }
        return true;
    }

    // Project the reference tree onto each subject in one traversal. Keep
    // same-topic ancestor links where possible; if a topic has several
    // disconnected branches, attach their roots to its first visible member.
    private static function project(array $tree, array $subject_ids, array &$parts, array &$parents): void
    {
        foreach ($tree as $uid => $children) {
            $subject = $subject_ids[$uid];
            $parent = $parents[$subject] ?? null;
            if (!isset($parts[$subject])) {
                $parts[$subject] = ['root' => $uid, 'children' => [], 'uids' => []];
            }
            else {
                $parts[$subject]['children'][$parent ?? $parts[$subject]['root']][] = $uid;
            }
            $parts[$subject]['children'][$uid] = [];
            $parts[$subject]['uids'][] = $uid;
            $parents[$subject] = $uid;
            self::project($children, $subject_ids, $parts, $parents);
            if ($parent === null) {
                unset($parents[$subject]);
            }
            else {
                $parents[$subject] = $parent;
            }
        }
    }

    private static function serialize_node($uid, array &$children): string
    {
        $branches = [];
        foreach ($children[$uid] as $child) {
            $branches[] = self::serialize_node($child, $children);
        }
        // THREAD permits spaces before a first child but not between branches.
        return '(' . $uid . ($branches ? ' ' . implode('', $branches) : '') . ')';
    }
}
