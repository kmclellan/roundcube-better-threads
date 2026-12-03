<?php
// SPDX-License-Identifier: MIT
// Exercise Roundcube's real THREAD parser and the partition's exact UID contract.
if (!function_exists('array_first')) {
    function array_first($array) { return reset($array); }
}
$lib = getenv('ROUNDCUBE_LIB') ?: '/usr/share/roundcube/program/lib/Roundcube';
require $lib . '/rcube_result_thread.php';
require $lib . '/rcube_result_index.php';
require dirname(__DIR__) . '/subject_threads.php';

function expect($test, $message) {
    if (!$test) throw new RuntimeException($message);
}
function thread($text) { return new rcube_result_thread('INBOX', '* THREAD ' . $text); }
function sorted($uids) { return new rcube_result_index('INBOX', '* SORT ' . $uids); }
function result($ref, $subject, $date) {
    return better_threads_partition::intersect(thread($ref), thread($subject), static fn() => sorted($date));
}
// A topic change within a reference chain, later reply returns to original topic,
// and another independent conversation happens to have the same subject.
$r = result('(1 2 (3 4)(5))(6 7)(8)', '(1 3 5 6 7)(2 4)(8)', '1 2 3 4 6 7 8 5');
expect($r instanceof rcube_result_thread, 'valid result');
expect($r->count() === 4 && $r->count_messages() === 8, 'exact split count');
expect($r->get_tree() === [2=>[4=>[]],6=>[7=>[]],8=>[],1=>[3=>[],5=>[]]],
    'same-topic projection and latest-date order: '.json_encode($r->get_tree()));
$uids = $r->get(); sort($uids, SORT_NUMERIC);
expect($uids == range(1,8), 'every UID exactly once');
$native = thread('(1 2 (3)(4))(5 6)');
$unchanged = better_threads_partition::intersect($native, thread('(1 2 3 4 5 6)'), static function() {
    throw new RuntimeException('unnecessary DATE sort');
});
expect($unchanged === $native, 'never merge native conversations, preserve unsplit tree');
// Entirely different subjects may leave every message standalone.
$r = result('(1 2 3)', '(1)(2)(3)', '2 3 1');
expect($r->get_tree() == [2=>[],3=>[],1=>[]], 'split singleton ordering');
// A missing parent (dummy root) must not lose visible messages.
$r = result('((1)(2 3))(4)', '(1 3)(2)(4)', '1 2 4 3');
expect($r->count()===3 && $r->count_messages()===4, 'dummy root retained');
expect(result('(1 2)', '(1)', '1 2') === null, 'missing UID rejected');
expect(result('(1 2)', '(1 2 3)', '1 2') === null, 'extra UID rejected');
expect(result('(1 2)(3)', '(1)(2)(2 3)', '1 2 3') === null, 'duplicate UID rejected');
expect(result('(1 2)', '(1)(2)', '1') === null, 'incomplete DATE sort rejected');
expect(result('(1 2)', '(1)(2)', '1 2 2') === null, 'duplicate sort UID rejected');
expect(better_threads_partition::intersect(thread(''), thread(''), static fn()=>null)->count()===0, 'empty folder');
expect(better_threads_partition::intersect(thread('(1)'), new rcube_result_thread('INBOX'), static fn()=>null)===null, 'failed subject query');
echo "PASS subject partition, exact UIDs, tree and date ordering, malformed results\n";
