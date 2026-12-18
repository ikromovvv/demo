import type { KillEvent, TeamInfo } from "./types";

export function duelStats(kills: KillEvent[], left:TeamInfo,right:TeamInfo) {
  const team = new Map([...left.players.map(id=>[id,1] as const), ...right.players.map(id=>[id,2] as const)]);
  const duels = new Map<string, number>();
  const opening = new Map<number,KillEvent>();
  const count = (a:string,b:string) => duels.get(a+":"+b) ?? 0;
  for(const k of kills){
    if(!k.attacker || !team.has(k.attacker) || !team.has(k.victim) || team.get(k.attacker)===team.get(k.victim))continue;
    duels.set(k.attacker+":"+k.victim,count(k.attacker,k.victim)+1);
    if((opening.get(k.round)?.tick ?? Infinity)>k.tick)opening.set(k.round,k);
  }
  return {count,opening:[...opening.values()].sort((a,b)=>a.round-b.round)};
}

/** Same first last-alive state as the parser, preserving unknown round outcomes. */
export function clutchAttempts(rounds: import("./types").RoundInfo[],kills:KillEvent[]) {
  const results:{id:string;round:number;tick:number;enemies:number;won:boolean|null}[]=[];
  const byRound=new Map<number,KillEvent[]>();
  for(const k of kills){
    if(!byRound.has(k.round))byRound.set(k.round,[]);
    byRound.get(k.round)!.push(k);
  }
  for(const round of rounds){
    const alive={T:new Set(round.t_players),CT:new Set(round.ct_players)};
    const seen=new Set<string>();
    for(const k of (byRound.get(round.number)??[]).sort((a,b)=>a.tick-b.tick)){
      alive.T.delete(k.victim);
      alive.CT.delete(k.victim);
      for(const side of ["CT","T"] as const){
        const enemies=alive[side==="CT"?"T":"CT"].size;
        if(alive[side].size!==1||!enemies)continue;
        const id=[...alive[side]][0];
        if(seen.has(id))continue;
        seen.add(id);
        results.push({id,round:round.number,tick:k.tick,enemies,won:round.winner?round.winner===side:null});
      }
    }
  }
  return results;
}
