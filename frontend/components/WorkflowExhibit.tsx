"use client";
import { useState } from "react";
import { ArrowLeft, ArrowRight, Blocks, CodeXml, ScanText, Check, ChevronRight } from "lucide-react";

const stages = [
  {name:"Requirement analysis", title:"Plan", icon:ScanText, intro:"Turn a brief into a project plan.", detail:"Describe who will use the app and what they need to do. Your agents identify constraints and propose a plan you can review.", items:["User stories","Acceptance criteria","Implementation plan"]},
  {name:"Prototype review", title:"Prototype", icon:Blocks, intro:"Try a working version of your idea.", detail:"Walk through the core interactions, request changes and compare revisions. Approve the exact version you want your agents to build.", items:["Interactive preview","Revision history","Version approval"]},
  {name:"Application engineering", title:"Build & deliver", icon:CodeXml, intro:"Follow the build from code to tests.", detail:"Start engineering when you’re ready. Follow agents as they implement the approved design, run checks and prepare your download.", items:["Source code","Test results","Application package"]},
];

export function WorkflowExhibit() {
  const [index,setIndex] = useState(0);
  const stage = stages[index];
  return <section className="mission-workflow" id="workflow" aria-labelledby="workflow-heading">
    <div className="workflow-head"><h2 id="workflow-heading">Inside the workflow</h2>
      <div><button aria-label="Previous workflow stage" onClick={()=>setIndex((index+2)%3)}><ArrowLeft size={17}/></button>
      <button aria-label="Next workflow stage" onClick={()=>setIndex((index+1)%3)}><ArrowRight size={17}/></button></div>
    </div>
    <div className="phase-list">{stages.map(({title,icon:Icon,intro},i)=>
      <button key={title} onClick={()=>setIndex(i)} aria-pressed={index===i} aria-controls="phase-detail">
        <Icon aria-hidden size={24}/><span><strong>{title}</strong>{intro}</span><ChevronRight size={17}/>
      </button>)}</div>
    <div className="phase-detail" id="phase-detail" aria-live="polite">
      <div><p className="mission-caption">Workflow study · {index+1} / 3</p><h3>{stage.name}</h3><p>{stage.detail}</p></div>
      <ul>{stage.items.map(item=><li key={item}><Check size={16}/>{item}</li>)}</ul>
    </div>
  </section>;
}