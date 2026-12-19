import test from 'node:test';
import assert from 'node:assert/strict';
import {readJourney,writeJourney} from '../src/commuter/journeyStorage.js';

test('restores selected Loko services without storing contact details or the whole timetable',()=>{
  const values=new Map();
  const storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};
  const settings={station:'KOTA',date:'2026-12-20',first:'12969',second:'14814',
    profile:'senior',familiar:false,sensitivity:'cautious',email:'private@example.com'};
  const hub={code:'KOTA',name:'Kota',remote:true,trains:[{no:'12969',day_num:3},
    {no:'14814',day_num:2},{no:'99999'}]};
  writeJourney(storage,settings,hub);
  const saved=readJourney(storage);
  assert.equal(saved.settings.first,'12969');
  assert.equal(saved.settings.profile,'senior');
  assert.equal(saved.settings.email,undefined);
  assert.equal(saved.remoteHub.trains.length,2);
});

test('handles unavailable or corrupt browser storage',()=>{
  assert.equal(readJourney({getItem:()=>'{broken'}),null);
  assert.equal(readJourney({getItem:()=>{throw Error('blocked')}}),null);
});
