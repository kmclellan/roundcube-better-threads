<?php
// SPDX-License-Identifier: MIT
class rcube_plugin {}
class rcube_utils { static function strtotime($x){ return strtotime($x); } }
class rcmail { static $instance; static function get_instance(){return self::$instance;} }
require dirname(__DIR__).'/better_threads.php';
function check($value,$message){if(!$value)throw new RuntimeException($message);}
function msg($uid,$depth,$parent,$arrival,$flags=[],$children=false,$folder='INBOX',$date=null){
    return (object)['uid'=>$uid,'folder'=>$folder,'depth'=>$depth,'parent_uid'=>$parent,
        'date'=>$date??$arrival,'internaldate'=>$arrival,'flags'=>$flags,
        'has_children'=>$children,'unread_children'=>0,'flagged_children'=>0,'list_cols'=>[]];
}
$a=msg(1,0,0,'2026-11-01T12:00:00Z',['SEEN'=>true],true);
$b=msg(2,1,1,'2026-11-02T12:00:00Z',['FLAGGED'=>true],true);
$c=msg(3,2,2,'2026-12-01T12:00:00Z',[],false,'INBOX','2026-10-01T12:00:00Z');
$d=msg(4,1,1,'2026-11-03T12:00:00Z',['SEEN'=>true]);
$e=msg(5,0,0,'2026-12-02T12:00:00Z');
$a->unread_children=2;$a->flagged_children=1;
$input=[$a,$b,$c,$d,$e];
$plugin=new better_threads;
$ordered=$plugin->newest_threads($input,'arrival');
check(array_column($ordered,'uid')===[3,4,2,1,5],'newest first within group; outer order unchanged');
check($ordered[0]->depth===0 && $ordered[0]->parent_uid===0 && $ordered[0]->has_children,'latest root');
check($ordered[0]->unread_children===1 && $ordered[0]->flagged_children===1,'root counts exclude itself');
foreach(array_slice($ordered,1,3) as $m){
    check($m->depth===1 && $m->parent_uid===3 && !$m->has_children,'flat display children');
}
check($a->depth===0 && $c->depth===2 && $a->unread_children===2,'original objects unchanged');
check($ordered[0]->flags===$c->flags && $ordered[0]->date===$c->date,'message data unchanged');
check(array_column($plugin->newest_threads($input,'date'),'uid')===[4,2,1,3,5],'sent date semantics');
$broken=clone $c;$broken->parent_uid=999;
check($plugin->newest_threads([$a,$b,$broken,$d,$e],'arrival')===[$a,$b,$broken,$d,$e],'missing parent retains original');
$bad=clone $c;$bad->internaldate='';
check($plugin->newest_threads([$a,$b,$bad,$d],'arrival')===[$a,$b,$bad,$d],'missing date retains original');
$wrong=clone $c;$wrong->folder='Sent';
check($plugin->newest_threads([$a,$b,$wrong,$d],'arrival')===[$a,$b,$wrong,$d],'mixed folder retains original');
check($plugin->newest_threads([$a,$b],'arrival')===[$a,$b],'incomplete count retains original');
$rc = new class {
    public $storage;
    public $config;
    function __construct() {
        $this->storage = new class {
            function get_threading(){return true;}
            function get_search_set(){return null;}
        };
        $this->config = new class {
            public $order='newest';
            function get($key,$default=null){return $key==='better_threads_order'?$this->order:$default;}
        };
    }
    function format_date($date){return $date;}
};
rcmail::$instance=$rc;
$_SESSION=['sort_col'=>'arrival'];
$_REQUEST=[];
$legacy=$plugin->message_dates(['messages'=>array_map(fn($h)=>clone $h,$input)]);
check(array_column($legacy['messages'],'uid')===[1,2,3,4,5],'old client receives native order');
$_REQUEST=['_'.'ta_view'=>'2'];
$previous=$plugin->message_dates(['messages'=>array_map(fn($h)=>clone $h,$input)]);
check(array_column($previous['messages'],'uid')===[1,2,3,4,5],'pre-rename client receives native order');
$_REQUEST=['_bt_view'=>'2'];
$new=$plugin->message_dates(['messages'=>array_map(fn($h)=>clone $h,$input)]);
check(array_column($new['messages'],'uid')===[3,4,2,1,5],'new client receives newest order');
$rc->config->order='oldest';
$old=$plugin->message_dates(['messages'=>array_map(fn($h)=>clone $h,$input)]);
check(array_column($old['messages'],'uid')===[1,2,3,4,5],'saved oldest option overrides new client');
echo "PASS newest-first presentation and old-client guard unit tests\n";
