import graphData from '../../../data/demo_station_graphs.json';

export const profiles=[
  {id:'light',label:'Solo / light bag'},
  {id:'luggage',label:'Heavy luggage'},
  {id:'senior',label:'Senior / slow pace'},
  {id:'lift_only',label:'Step-free / lift-only'}
];
const mappedStations=graphData.stations.map(graph=>({
  code:graph.station_code, name:graph.station_name, graph,
  trains:[
    {no:'12124',name:'Deccan Queen',pf:graph.default_from_pf,time:'18:12'},
    {no:'11007',name:'Deccan Express',pf:graph.default_to_pf,time:'18:30'},
    {no:'12110',name:'Panchavati Express',pf:graph.platforms[2]??graph.default_to_pf,time:'18:38'}
  ]
}));
// Keep the existing Mumbai CSMT demo option even without a mapped graph.
export const stations=[...mappedStations,{
  code:'CSMT',name:'Mumbai CSMT',
  trains:[
    {no:'12124',name:'Deccan Queen',pf:2,time:'18:12'},
    {no:'11007',name:'Deccan Express',pf:4,time:'18:30'},
    {no:'12110',name:'Panchavati Express',pf:6,time:'18:38'}
  ]
}];
export function stationSettings(code) {
  const station=stations.find(s=>s.code===code);
  return {station:code,first:station.trains[0].no,second:station.trains[1].no,
    fromPf:station.trains[0].pf,toPf:station.trains[1].pf};
}
