import {useCallback, useEffect, useState} from 'react';

export function usePlayback(pollCount) {
  const [cursor,setIndex]=useState(0);
  const [playing,setPlaying]=useState(false);
  const [speed,setSpeed]=useState(1200);
  const setCursor=useCallback(value=>{
    setPlaying(false);
    setIndex(Math.max(0,Math.min(Math.max(0,pollCount-1),Number(value)||0)));
  },[pollCount]);
  useEffect(()=>{setIndex(0);setPlaying(false)},[pollCount]);
  useEffect(()=>{
    if(!playing||pollCount<2)return;
    if(cursor>=pollCount-1) {setPlaying(false);return}
    const timer=setTimeout(()=>setIndex(i=>Math.min(pollCount-1,i+1)),speed);
    return ()=>clearTimeout(timer);
  },[playing,pollCount,speed,cursor]);
  const play=()=>{
    if(pollCount<2)return;
    if(cursor>=pollCount-1)setIndex(0);
    setPlaying(true);
  };
  const pause=()=>setPlaying(false);
  return {cursor,setCursor,playing,speed,setSpeed,play,pause,
    stepBack:()=>setCursor(cursor-1),stepForward:()=>setCursor(cursor+1),reset:()=>setCursor(0)};
}
