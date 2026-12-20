import React from 'react';
import {ConnectionTile,FeedTile,JourneyActionTile,JourneyLegTile,MetricTile,ProfilePicker,RiskTile} from './Cards';
import {StationMap} from './StationMap';

export function BentoDashboard({
  settings,update,hub,first,second,trip,liveJourney,monitor,route,
  connectionMinutes,liveConnection,sampleMode,onSetup,onAlerts,mapError
}) {
  const mapped=hub?.graph;
  const hasRouteValue=key=>Number.isFinite(route?.[key]);
  return <div className="bento-grid overview-bento">
    <RiskTile trip={trip} sourceLabel={sampleMode?'SAMPLE DATA':
      trip?.scheduledOnly||trip?.source?.toLowerCase().includes('scheduled')?'SCHEDULED ONLY':
        hub?.remote?'LOKO LIVE':'FOG API'}
      sampleMode={sampleMode} monitor={monitor}/>
    <JourneyLegTile leg="arrival" train={first} live={liveJourney?.arrival} station={hub?.name||hub?.code}
      sampleMode={sampleMode}/>
    <JourneyLegTile leg="departure" train={second} live={liveJourney?.departure} station={hub?.name||hub?.code}
      sampleMode={sampleMode}/>
    <ConnectionTile minutes={connectionMinutes} live={liveConnection} sampleMode={sampleMode}/>
    {hasRouteValue('mu_buf_min')&&<MetricTile title="Transfer buffer" value={route.mu_buf_min} unit=" min"
      caption={settings.profile.replaceAll('_',' ')} slot="c" sampleMode={sampleMode}/>}
    {hasRouteValue('distance_m')&&<MetricTile title="Walking distance" value={route.distance_m} unit=" m"
      caption="Mapped station route" slot="e" sampleMode={sampleMode}/>}
    {hasRouteValue('walking_min')&&<MetricTile title="Walk time" value={route.walking_min} unit=" min"
      caption="Estimated from mapped route" slot="b" sampleMode={sampleMode}/>}
    {(monitor||hub?.remote)&&<FeedTile trip={trip} monitor={monitor} sampleMode={false}/>}
    <ProfilePicker settings={settings} update={update}/>
    {mapped&&<StationMap graph={mapped} route={route} settings={settings} update={update} error={mapError}
      className="bento-tile station-map w2 h2" tileSlot="f" tileLabel={sampleMode?'SAMPLE MAP':'STATION MAP'}/>}
    <JourneyActionTile onSetup={onSetup} onAlerts={onAlerts}/>
  </div>;
}
