export const scenes = ["Dust II","Mirage","Inferno","Nuke","Ancient","Anubis"] as const;
export function TrainingScene({name}:{name:string}) {
  const key=name.toLowerCase().replace(/^de_/,"").replaceAll(" ","").replace("dustii","dust2");
  const index=["dust2","mirage","inferno","nuke","ancient","anubis"].indexOf(key);
  if(index<0)return null;
  return <span className="training-scene" aria-hidden>
    <span style={{backgroundPosition:(index%2?"99.5%":"0.5%")+" "+["0.35%","50%","99.65%"][Math.floor(index/2)]}}/>
  </span>;
}
