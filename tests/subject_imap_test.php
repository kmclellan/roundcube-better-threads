<?php
// SPDX-License-Identifier: MIT
// Isolate the IMAP transport while exercising the real result objects.
if (!function_exists('array_first')) {
    function array_first($array) { return reset($array); }
}
$lib = getenv('ROUNDCUBE_LIB') ?: '/usr/share/roundcube/program/lib/Roundcube';
require $lib . '/rcube_result_thread.php';
require $lib . '/rcube_result_index.php';

class rcube_imap_generic
{
    public $responses = [], $date_response, $calls = [], $caps = true;
    public function thread($mailbox, $algorithm = 'REFERENCES', $criteria = '', $return_uid = false, $encoding = 'US-ASCII') {
        $this->calls[] = [$algorithm,$criteria,$return_uid,$encoding];
        return array_shift($this->responses);
    }
    public function sort($mailbox, $field = 'ARRIVAL', $criteria = '', $return_uid = false, $encoding = 'US-ASCII') {
        $this->calls[] = ['SORT',$criteria,$return_uid,$field];
        return $this->date_response;
    }
    public function getCapability($cap) { return $this->caps; }
    public static function compressMessageSet($uids) { sort($uids,SORT_NUMERIC);return implode(',',$uids); }
}
class rcmail
{
    static $instance;
    public static function get_instance() { return self::$instance; }
}
rcmail::$instance = (object)['output' => new class {
    public $warnings = 0;
    public function show_message($message,$type) { $this->warnings++; }
}];
require dirname(__DIR__) . '/subject_imap.php';
function expect($test,$message) { if (!$test) throw new RuntimeException($message); }
function t($s) { return new rcube_result_thread('INBOX','* THREAD '.$s); }
function driver($responses,$caps=true) {
    $d=new better_threads_imap;
    $d->responses=$responses;$d->caps=$caps;
    $d->date_response=new rcube_result_index('INBOX','* SORT 1 2 3');
    return $d;
}
$native=t('(1 2 3)');
$subject=t('(1 3)(2)');
$d=driver([$native,$subject]);
$r=$d->thread('INBOX','REFS','UNDELETED',true,'UTF-8');
expect($r->get_tree()===[2=>[],1=>[3=>[]]],'native result refined and date ordered');
expect($d->calls===[['REFS','UNDELETED',true,'UTF-8'],['ORDEREDSUBJECT','UID 1,2,3',true,'US-ASCII'],['SORT','UID 1,2,3',true,'DATE']],'same UID snapshot for all commands');
$d=driver([$native],false);
expect($d->thread('INBOX','REFS','',true)===$native && count($d->calls)===1,'unsupported capabilities preserve native');
$d=driver([$native]);
expect($d->thread('INBOX','REFS','',false)===$native && count($d->calls)===1,'non-UID use is native');
$d=driver([$native]);
expect($d->thread('INBOX','ORDEREDSUBJECT','',true)===$native && count($d->calls)===1,'subject-only server algorithm untouched');
$d=driver([t('')]);
expect($d->thread('INBOX','REFS','',true)->is_empty() && count($d->calls)===1,'empty folder');
$d=driver([$native,t('(1 2)'),$native,$subject]);
expect(!$d->thread('INBOX','REFS','',true)->is_error() && count($d->calls)===5,'retry mismatched partition exactly once');
$d=driver([$native,t('(1 2)'),$native,t('(1 2)')]);
expect($d->thread('INBOX','REFS','',true)->is_error() && count($d->calls)===4,'persistent mismatch fails closed');
expect(rcmail::$instance->output->warnings===1,'visible warning after failure');
// Large fragmented folders use the original criteria instead of sending an
// overlong UID command, while still validating exact UID membership.
$ids=range(100001,140001,20);
$many=t('('.implode(')(',$ids).')');
$d=driver([$many,$many]);
expect($d->thread('INBOX','REFS','UNDELETED',true,'UTF-8')===$many,'large snapshot succeeds');
expect($d->calls===[['REFS','UNDELETED',true,'UTF-8'],['ORDEREDSUBJECT','UNDELETED',true,'UTF-8']],'bounded UID command');
echo "PASS IMAP snapshot, capability fallback, retry, fail-closed and large-set handling\n";
