// Local preview mirrors the core graph's weighted Dijkstra and buffer model.
// All distances and lift waits in the demo overlay are estimates.
const profiles={
  light:[1,0,1.2],luggage:[1.25,1.5,2],senior:[1.4,2,2.5],lift_only:[1.3,2,2.2]
};
export function previewRoute(graph,settings,allowStairs=false) {
  const {fromPf,toPf,fromPosition,toPosition,profile,familiar}=settings;
  const nodeId=(pf,pos)=>'PF'+pf+(pos==='middle'?'':'_'+pos.toUpperCase());
  const start=nodeId(fromPf,fromPosition), end=nodeId(toPf,toPosition);
  const requireFree=profile!=='light'&&!allowStairs;
  const adj={}, dimmed=[];
  const blend=(1.1-.85)/.35;
  for (const e of graph.edges) {
    if (requireFree&&!e.step_free) {dimmed.push(e.id);continue}
    const weight=Math.max(.1,e.walk_min*(1+(e.crowd_factor-1)*blend));
    (adj[e.source]??=[]).push([e.target,e,weight]);
    (adj[e.target]??=[]).push([e.source,e,weight]);
  }
  const dist={[start]:0}, prev={}, seen=new Set();
  while (true) {
    const u=Object.keys(dist).filter(k=>!seen.has(k)).sort((a,b)=>dist[a]-dist[b])[0];
    if (!u||u===end) break;
    seen.add(u);
    for (const [v,e,w] of adj[u]??[]) {
      if (dist[u]+w<(dist[v]??Infinity)) {dist[v]=dist[u]+w;prev[v]=[u,e]}
    }
  }
  if (dist[end]==null) return requireFree?previewRoute(graph,settings,true):null;
  const ids=[end], edges=[];
  while (ids[0]!==start) {const [p,e]=prev[ids[0]];ids.unshift(p);edges.unshift(e)}
  const raw=start===end?1.5:edges.reduce((n,e)=>n+e.walk_min,0);
  const [pace,offset,sigma]=profiles[profile]??profiles.light;
  const effective=raw*pace*1.1*1.15;
  const mu=effective+offset+(familiar?0:2.5);
  const sigmaBuf=Math.sqrt((sigma*1.15)**2+(.12*effective)**2+(familiar?0:.8)**2);
  const distance=edges.reduce((n,e)=>n+(e.distance_m??0),0);
  return {nodes:graph.nodes,edges:graph.edges,shortest_path_ids:ids,
    shortest_path_edges:edges.map(e=>e.id),dimmed_edge_ids:dimmed,
    step_free_fallback_used:allowStairs,
    mu_buf_min:+mu.toFixed(2),sigma_buf_min:+sigmaBuf.toFixed(2),
    distance_m:+distance.toFixed(1),walking_speed_mps:+(1.3/pace).toFixed(2),
    walking_min:+(distance/(1.3/pace)/60).toFixed(2),
    svg_viewbox:graph.svg_viewbox};
}
export function previewRisk(route,settings,first,second) {
  if (!route||!first||!second) return null;
  const minutes=time=>{
    if (typeof time!=='string'||!/^\d{1,2}:\d{2}$/.test(time)) return null;
    const [hour,minute]=time.split(':').map(Number);
    return hour*60+minute;
  };
  const arrive=minutes(first.arr_time||first.time);
  const depart=minutes(second.dep_time||second.time);
  if (arrive===null||depart===null) return null;
  const gap=depart>arrive?depart-arrive:depart+1440-arrive;
  const margin=gap-route.mu_buf_min;
  const sigma=Math.sqrt(route.sigma_buf_min**2+36);
  const x=margin/sigma, t=1/(1+.2316419*Math.abs(x));
  const tail=.39894228*Math.exp(-x*x/2)*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));
  const p=x>=0?tail:1-tail;
  return {trip_id:'demo-trip',p_miss:p,margin_min:+margin.toFixed(2),sigma_eff:+sigma.toFixed(2),
    alert_state:p>=.70?'CRITICAL':p>=(settings.sensitivity==='cautious'?.30:.35)?'AT_RISK':'WATCHING',
    stale_min:0,next_poll_at:new Date(Date.now()+120000).toISOString()};
}

export function previewScheduledRisk(route,settings,first,second) {
  const estimate=previewRisk(route,settings,first,second);
  return estimate?{...estimate,scheduledOnly:true,
    source:'Scheduled-only estimate (assumes on-time arrival)'}:null;
}
