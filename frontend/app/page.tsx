import Image from "next/image";
import reviewImage from "../public/images/review-studio.png";
import { SampleBench } from "@/components/SampleBench";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, CirclePlay, ScanLine, GitPullRequest, PackageCheck } from "lucide-react";
import { WorkflowExhibit } from "@/components/WorkflowExhibit";
import { Mark } from "@/components/Mark";
import "./landing.css";

export default function HomePage() {
  return <main className="mission-home">
    <a href="#brief" className="mission-skip">Skip to introduction</a>
    <header className="mission-nav">
      <Link href="/" className="mission-brand"><Mark/>AgentForge</Link>
      <nav aria-label="Main navigation">
        <a href="#workflow">Workflow</a><a href="#examples">Examples</a><a href="#delivery">Delivery</a><a href="#questions">FAQ</a>
      </nav>
      <div className="mission-account"><Link href="/login">Sign in</Link><Link href="/register" className="mission-nav-cta">Get started <ArrowUpRight size={16}/></Link></div>
    </header>
    <section className="mission-hero" id="brief" aria-labelledby="mission-title">
      <div className="mission-copy">
        <p className="mission-caption"><span/>Autonomous software engineering</p>
        <h1 id="mission-title">From idea to<br/><em>working software.</em></h1>
        <p className="mission-deck">Describe your app. AI agents plan it, build a prototype for your approval, then write and test the code.</p>
        <div className="mission-actions"><Link href="/register" className="mission-cta">Start building <ArrowRight size={18}/></Link><a href="#workflow"><CirclePlay size={19}/>See how it works</a></div>
      </div>
      <div className="mission-art" aria-hidden="true"/>
    </section>
    <WorkflowExhibit/>
    <SampleBench/>
    <section className="review-feature" id="review"><div className="tour-title"><p className="mission-caption">Versioned prototype review</p><h2>Review every revision</h2><p>Open the prototype, try the critical flow, and leave a revision request while the details are fresh. Approval belongs to the version you reviewed.</p></div>
      <figure><Image src={reviewImage} alt="Library prototype open in AgentForge with revision feedback, version selection, and validation results" sizes="(max-width:760px) 90vw, 55vw"/><figcaption>From the workspace · Library intake, version 2</figcaption></figure></section>
    <section className="handoff-section" id="delivery"><div className="tour-title"><p className="mission-caption">Engineering handoff</p><h2>What comes with the build?</h2></div>
      <div className="handoff-grid">{[
        ["Engineering record","Follow the project’s stages and see which agents ran, when they finished, and where a retry was needed."],
        ["Test evidence","Inspect recorded checks, debugging attempts and security findings before you take delivery."],
        ["Application package","Download the generated project files and review the documentation and deployment artifacts produced for your build."]
      ].map(([title,text],i)=><article key={title}>{i===0 ? <GitPullRequest/> : i===1 ? <ScanLine/> : <PackageCheck/>}<h3>{title}</h3><p>{text}</p></article>)}</div></section>
    <section id="questions" className="tour-faq"><div className="tour-title"><p className="mission-caption">Before you start</p><h2>Frequently asked questions</h2></div><div>{[
      ["What should I put in my brief?","Describe the people who will use the software, the decisions they make, and what success looks like. Include an example input and the outcome you expect."],
      ["Can I change the prototype?","Yes. Open the review studio and describe the change. When the next version is ready, try the workflow again before approving it."],
      ["When does full engineering begin?","First approve the reviewed prototype version. Then start engineering from the project workspace when you are ready."],
      ["Where do I find the finished application?","Open the completed project’s Result view for its preview and downloadable package. Project artifacts and downloads are also available in the workspace."]
    ].map(([q,a])=><details key={q}><summary>{q}</summary><p>{a}</p></details>)}</div></section>
    <section className="launch-section"><div><p className="mission-caption">Start your project</p><h2>Ready to build?</h2><Link className="mission-cta" href="/register">Create a workspace <ArrowUpRight size={18}/></Link></div></section>
    <footer className="mission-footer"><Link className="mission-brand" href="/"><Mark/>AgentForge</Link><Link href="/login">Open workspace <ArrowRight size={16}/></Link></footer>
  </main>;
}
