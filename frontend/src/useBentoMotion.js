import {useLayoutEffect} from 'react';
import {animate,stagger} from 'animejs';

export function useBentoMotion(rootRef,trigger) {
  useLayoutEffect(()=>{
    const root=rootRef.current;
    if(!root||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return undefined;
    const tiles=[...root.querySelectorAll('[data-bento-tile]')];
    if(!tiles.length)return undefined;
    const entrance=animate(tiles,{
      opacity:[0,1],y:[22,0],scale:[0.97,1],
      duration:760,ease:'out(4)',delay:stagger(52,{from:'center'})
    });
    const hovers=[];
    const cleanups=tiles.map(tile=>{
      const onEnter=()=>{
        hovers.push(animate(tile,{scale:[1,1.012,1],duration:680,ease:'outElastic(1,.5)'}));
      };
      tile.addEventListener('pointerenter',onEnter);
      return ()=>tile.removeEventListener('pointerenter',onEnter);
    });
    return ()=>{
      entrance.pause();
      hovers.forEach(animation=>animation.pause());
      cleanups.forEach(cleanup=>cleanup());
    };
  },[rootRef,trigger]);
}
