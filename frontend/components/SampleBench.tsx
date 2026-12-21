"use client";

import { useState } from "react";
import { ArrowRight, Check } from "lucide-react";

const examples = [
  {name:"Field operations",brief:"Let a field lead assign the next open inspection and see who owns it.",labels:["Site","Task","Assigned inspector"],values:["North array","Inspect cooling loop"],options:["Alex Chen","Sam Rivera","Jo Park"],action:"Assign inspection",result:"Assigned to"},
  {name:"Forecasting",brief:"Let a planner estimate next week’s demand from recent orders using a moving average.",labels:["Weekly orders","Method","History window"],values:["84 · 108 · 96 · 120","Moving average"],options:["2 weeks","3 weeks","4 weeks"],action:"Calculate forecast",result:"Estimated orders"},
  {name:"Creative tools",brief:"Help an editor send the right cut of a film to the next reviewer.",labels:["Project","Revision","Review destination"],values:["After Hours","Director’s cut · v3"],options:["Sound desk","Color suite","Final review"],action:"Route revision",result:"Sent to"}
];

export function SampleBench() {
  const [index,setIndex] = useState(0);
  const [choice,setChoice] = useState(0);
  const [result,setResult] = useState("");
  const item=examples[index];
  function selectExample(i:number) {setIndex(i);setChoice(0);setResult("");}
  function run() {
    const weeks=[84,108,96,120].slice(-(choice+2));
    setResult(index===1 ? String(Math.round(weeks.reduce((a,b)=>a+b,0)/weeks.length)) : item.options[choice]);
  }
  return <section className="sample-section" id="examples"><div className="tour-title"><p className="mission-caption">Interactive examples</p><h2>Try a sample workflow</h2><p>Switch domains and try one decision from each sample workflow.</p></div>
    <div className="sample-bench"><div className="sample-library">
      <div className="sample-picker" aria-label="Sample workflows" role="group">{examples.map((example,i)=><button key={example.name} aria-pressed={index===i} onClick={()=>selectExample(i)}>{example.name}</button>)}</div>
      <blockquote key={index}>“{item.brief}”</blockquote>
    </div><div className="sample-instrument"><div className="sample-chrome"><span aria-hidden>● ● ●</span>Local demo</div>
      <div className="sample-fields"><dl>{item.values.map((v,i)=><div key={v}><dt>{item.labels[i]}</dt><dd>{v}</dd></div>)}</dl>
      <label htmlFor="sample-choice">{item.labels[2]}</label><select id="sample-choice" value={choice} onChange={e=>{setChoice(Number(e.target.value));setResult("");}}>{item.options.map((o,i)=><option key={o} value={i}>{o}</option>)}</select>
      <button onClick={run}>{item.action}<ArrowRight size={16}/></button><p className="sample-result" role="status">{result && <><Check size={15}/>{item.result} · {result}</>}</p></div>
    </div></div></section>;
}
