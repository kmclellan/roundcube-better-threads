<?php
// SPDX-License-Identifier: MIT
class rcube_plugin { function add_hook($a,$b){} function include_script($x){} function include_stylesheet($x){} }
class rcube_utils { static function strtotime($x){ return strtotime($x); } }
class rcmail {
    static $instance;
    static function get_instance(){return self::$instance;}
}
require dirname(__DIR__).'/better_threads.php';
function expect($truth,$message) { if (!$truth) throw new RuntimeException($message); }
function header_for($date,$arrival,$existing=[]) {
    return (object)['date'=>$date,'internaldate'=>$arrival,'list_cols'=>$existing];
}
$mock = new class {
    public $storage;
    public $config;
    function __construct(){
        $this->storage = new class {
            public $threading='REFS', $search=null;
            function get_threading(){return $this->threading;}
            function get_search_set(){return $this->search;}
        };
        $this->config = new class { function get($key){return '';} };
    }
    function format_date($date){return '<unsafe & date> '.gmdate('c',strtotime($date));}
};
rcmail::$instance=$mock;
$plugin=new better_threads;
$_SESSION=['sort_col'=>'arrival'];
$root=header_for('2026-11-01T01:00:00Z','2026-12-03T09:00:00Z');
$reply=header_for('2026-11-02T01:00:00Z','2026-12-03T10:00:00Z');
$invalid=header_for('', '');
$foreign=header_for('2026-11-01T01:00:00Z','2026-12-03T09:00:00Z',['date'=>'other plugin']);
$input=['messages'=>[$root,$reply,$invalid,$foreign], 'cols'=>['date','subject']];
$result=$plugin->message_dates($input);
expect(str_contains($root->list_cols['date'],'data-epoch="'.strtotime($root->internaldate).'"'),'arrival epoch');
expect(str_contains($reply->list_cols['date'],'&lt;unsafe &amp; date&gt;'),'safe HTML');
expect($root->date==='2026-11-01T01:00:00Z','message date unchanged');
expect($invalid->list_cols===[],'invalid timestamp unchanged');
expect($foreign->list_cols['date']==='other plugin','existing date hook unchanged');
expect($result['cols']===$input['cols'],'columns unchanged');
foreach (['date',''] as $mode) {
    $_SESSION['sort_col']=$mode;
    $m=header_for('2026-11-01T01:00:00Z','2026-12-03T09:00:00Z');
    $plugin->message_dates(['messages'=>[$m]]);
    expect(str_contains($m->list_cols['date'],'data-epoch="'.strtotime($m->date).'"'),'sent epoch');
}
foreach (['subject','from'] as $mode) {
    $_SESSION['sort_col']=$mode;
    $m=header_for('2026-11-01T01:00:00Z','2026-12-03T09:00:00Z');
    $plugin->message_dates(['messages'=>[$m]]);
    expect($m->list_cols===[],'non-temporal sort unchanged');
}
$_SESSION['sort_col']='arrival';
foreach ([['REFS',['criteria']], [false,null]] as [$threading,$search]) {
    $mock->storage->threading=$threading;
    $mock->storage->search=$search;
    $m=header_for('2026-11-01T01:00:00Z','2026-12-03T09:00:00Z');
    $plugin->message_dates(['messages'=>[$m]]);
    expect($m->list_cols===[],'search and plain view unchanged');
}
echo "PASS PHP hook tests\n";
