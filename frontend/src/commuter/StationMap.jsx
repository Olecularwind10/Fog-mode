import React from 'react';
import {Footprints, Map, Ruler} from 'lucide-react';
import {getStationImage} from '../replay/stationImages';

export function StationMap({graph,route,settings:s,update,error,readOnly=false,showControls=true,className='panel station-map',tileSlot,tileLabel,title,description,stationImageUrl}) {
  const resolvedImageUrl=stationImageUrl??getStationImage(graph?.station_code,graph?.station_name);
  const nodes=Object.fromEntries((route?.nodes??[]).map(n=>[n.id,n]));
  const active=new Set(route?.shortest_path_edges??[]);
  const dimmed=new Set(route?.dimmed_edge_ids??[]);
  const view=route?.svg_viewbox??graph.svg_viewbox??{width:920,height:420};
  const path=(a,b)=>'M '+a.x+' '+a.y+' L '+b.x+' '+b.y;
  const controls=(prefix,pfKey,posKey)=> <div className="map-controls">
    <label>{prefix} platform<select value={s[pfKey]} disabled={readOnly} onChange={e=>update({[pfKey]:e.target.value})}>
      {graph.platforms.map(p=><option key={p} value={p}>PF {p}</option>)}
    </select></label>
    <label>{prefix} coach position<select value={s[posKey]} disabled={readOnly} onChange={e=>update({[posKey]:e.target.value})}>
      {['front','middle','rear'].map(p=><option key={p} value={p}>{p[0].toUpperCase()+p.slice(1)}</option>)}
    </select></label>
  </div>;
  return <section className={className} data-slot={tileSlot} data-bento-tile={tileSlot?'':undefined}>
    <div className="panel-head"><div className="panel-icon"><Map size={20}/></div>
      <div><h2>{title||'Station transfer map'}</h2><p>{graph.station_name} · {graph.station_code}</p></div>
      {tileLabel&&<span className="data-chip">{tileLabel}</span>}</div>
    {description&&<p className="map-description">{description}</p>}
    {showControls&&<div className="map-controls-wrap">{controls('Arrival','fromPf','fromPosition')}{controls('Departure','toPf','toPosition')}</div>}
    <div className="map-drawing">
      {route?.is_fallback_heuristic||!route?<p className="map-notice">No mapped route for this selection.</p>:
      <svg viewBox={'0 0 '+view.width+' '+view.height} role="img" aria-label="Illustrative platform transfer route">
        <defs><pattern id="map-grid" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="currentColor" opacity=".15"/></pattern></defs>
        <rect width={view.width} height={view.height} fill="url(#map-grid)"/>
        {Object.values(nodes).filter(n=>n.type==='platform').map(n=><g key={n.id}>
          {nodes[n.id+'_FRONT']&&nodes[n.id+'_REAR']&&<line x1={nodes[n.id+'_FRONT'].x} y1={nodes[n.id+'_FRONT'].y} x2={nodes[n.id+'_REAR'].x} y2={nodes[n.id+'_REAR'].y} className="platform-bar"/>}
          <text x={graph.geometry_status==='osm_with_inferred_access'?n.x:12} y={graph.geometry_status==='osm_with_inferred_access'?n.y-10:n.y+4} textAnchor={graph.geometry_status==='osm_with_inferred_access'?'middle':'start'} className="platform-label">{'PF '+n.platform}</text>
        </g>)}
        {(route.edges??[]).filter(e=>nodes[e.source]&&nodes[e.target]).map(e=><path key={e.id}
          d={path(nodes[e.source],nodes[e.target])} className={'map-edge '+(dimmed.has(e.id)?'dimmed':'')}/>)}
        {(route.edges??[]).filter(e=>active.has(e.id)&&nodes[e.source]&&nodes[e.target]).map(e=><path key={e.id}
          d={path(nodes[e.source],nodes[e.target])} className="route-edge"/>)}
        {Object.values(nodes).filter(n=>['stairs','lift','escalator','ramp'].includes(n.type)).map(n=><circle key={n.id} cx={n.x} cy={n.y} r="4" className="access-node"/>)}
        {[route.shortest_path_ids?.[0],route.shortest_path_ids?.at(-1)].map((id,i)=>nodes[id]&&<circle key={i} cx={nodes[id].x} cy={nodes[id].y} r="8" className="endpoint"/>)}
      </svg>}
    </div>
    <div className="map-legend"><span><i className="route-key"/> Recommended route</span><span><i/> Other paths</span><span><i className="dim-key"/> Excluded stairs</span></div>
    <div className="map-metrics">
      <div><Ruler size={18}/> <span>Distance <b>{route?.distance_m??'—'} m</b></span></div>
      <div><Footprints size={18}/> <span>Transfer buffer <b>{route?.mu_buf_min??'—'} min</b></span></div>
      <div><Footprints size={18}/> <span>Assumed speed <b>{route?.walking_speed_mps??'—'} m/s</b></span></div>
    </div>
    <p className="map-disclaimer">{graph.schematic_note} Front and rear refer to the schematic orientation. Walking speeds and lift waits are assumptions. The buffer includes modeled crowd, fog and profile adjustments.</p>
    {graph.source_urls?.map(url=><a className="map-source" key={url} href={url} target="_blank" rel="noreferrer">{url.includes('openstreetmap')?'© OpenStreetMap contributors':'D’source visual reference'}</a>)}
    {error&&<p className="map-disclaimer" role="status">{error}</p>}
    {route?.step_free_fallback_used&&<p className="map-disclaimer" role="alert">No verified step-free route was found. The displayed route may contain stairs.</p>}
    {resolvedImageUrl&&<div className="station-photo-wrap"><img src={resolvedImageUrl} alt={`${graph.station_name||graph.station_code} wayfinding map`} className="station-photo"/></div>}
  </section>;
}
