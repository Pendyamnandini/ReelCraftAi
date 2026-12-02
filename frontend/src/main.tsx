import {useEffect,useRef,useState,type ReactNode} from 'react';
import {createRoot} from 'react-dom/client';
import {motion} from 'framer-motion';
import {Activity, AudioLines, Captions, Check, ChevronDown, Clapperboard, Download, Film, FlaskConical, FolderOpen, House, Layers3, Plus, Redo2, SlidersHorizontal, Sparkles, Trash2, Undo2, Upload, Video as VideoIcon, X} from 'lucide-react';
import {api,upload,watch,type Cue,type Health,type Media,type Preset,type Progress,type Project,type Scene,type Style,type Video} from './api';
import './studio.css';

const paths=['Dashboard','Create Reel','Style Lab','Storyboard','Video Editor','Export Library'] as const;
type Page=typeof paths[number];
const icons=[House,Sparkles,FlaskConical,Layers3,SlidersHorizontal,FolderOpen];
const ratios=['9:16','1:1','16:9'];
const captions=['bold','minimal','highlight','karaoke','off'];
const positions=['bottom','center','top'];
const fonts=['Arial','DejaVu Sans','Georgia','Nirmala UI','Noto Sans Devanagari','Noto Sans Telugu'];
const transitions=['cut','fade','crossfade','slide'];
const animations=['none','zoom-in','zoom-out','pan'];
const blankScene:Scene={duration:3,script:'',visual:'',media:'',caption:'',animation:'zoom-in',transition:'cut',audio:'',trim:0};
const blankStyle:Style={name:'Untitled style',ratio:'9:16',target_duration:15,palette:['#24164b','#aa86ff','#57e4d1'],typography:'Default sans serif',caption_style:'bold',caption_position:'bottom',caption_font:'Arial',average_scene_duration:3,transition:'cut',animation:'zoom-in',pace:'moderate',audio:{},intro:'',outro:'',measured:[],confidence:{}};
const url=(id:string,ext='mp4')=>'/api/exports/'+id+'/'+ext;
const seconds=(n:number)=>n.toFixed(1)+'s';

function Field({label,children}:{label:string;children:ReactNode}){
  return <label className="field"><span>{label}</span>{children}</label>;
}
function Select({value, onChange, items}:{value:string;onChange:(v:string)=>void;items:(string|[string,string])[]}){
  return <span className="select"><select value={value} onChange={event=>onChange(event.target.value)}>{items.map(item=>{const [id,name]=typeof item==='string'?[item,item]:item;return <option key={id} value={id}>{name}</option>;})}</select><ChevronDown size={14}/></span>;
}
function Drop({label,accept,onFiles}:{label:string;accept:string;onFiles:(files:File[])=>void}){
  const [hover,setHover]=useState(false);
  return <label className={'drop '+(hover?'hover':'')} onDragOver={e=>{e.preventDefault();setHover(true);}} onDragLeave={()=>setHover(false)} onDrop={e=>{e.preventDefault();setHover(false);onFiles(Array.from(e.dataTransfer.files));}}>
    <Upload size={19}/><strong>{label}</strong><small>Drop files here or browse</small>
    <input type="file" multiple accept={accept} onChange={e=>{onFiles(Array.from(e.target.files||[]));e.target.value='';}}/>
  </label>;
}
function Empty({children}:{children:ReactNode}){
  return <div className="empty"><Film size={24}/><p>{children}</p></div>;
}

function App(){
  const [page,setPage]=useState<Page>('Dashboard');
  const [projects,setProjects]=useState<Project[]>([]);
  const [videos,setVideos]=useState<Video[]>([]);
  const [styles,setStyles]=useState<Style[]>([]);
  const [presets,setPresets]=useState<Preset[]>([]);
  const [health,setHealth]=useState<Health>();
  const [project,setProject]=useState<Project>();
  const [library,setLibrary]=useState<Media[]>([]);
  const [style,setStyle]=useState<Style>();
  const [refs,setRefs]=useState<Media[]>([]);
  const [referenceName,setReferenceName]=useState('Reference study');
  const [sceneIndex,setSceneIndex]=useState(0);
  const [preview,setPreview]=useState<Video>();
  const [previewStale,setPreviewStale]=useState(false);
  const [modal,setModal]=useState<Video>();
  const [progress,setProgress]=useState<Progress>();
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState('');
  const [undo,setUndo]=useState<Project[]>([]);
  const [redo,setRedo]=useState<Project[]>([]);
  const [lang,setLang]=useState('en');
  const [recorder,setRecorder]=useState<MediaRecorder>();
  const active=useRef(false);
  const player=useRef<HTMLVideoElement>(null);

  async function refresh(){
    const [p,v,s,t,h]=await Promise.all([api<Project[]>('/projects'),api<Video[]>('/exports'),api<Style[]>('/styles'),api<Preset[]>('/templates'),api<Health>('/health')]);
    setProjects(p);setVideos(v);setStyles(s);setPresets(t);setHealth(h);
  }
  useEffect(()=>{void refresh().catch(e=>setNotice(e.message));},[]);
  useEffect(()=>{if(!notice)return;const timer=setTimeout(()=>setNotice(''),7000);return()=>clearTimeout(timer);},[notice]);

  async function task(fn:()=>Promise<void>){
    if(active.current)return;
    active.current=true;setBusy(true);setNotice('');
    try{await fn();}catch(error){setNotice(error instanceof Error?error.message:String(error));}
    finally{active.current=false;setBusy(false);setProgress(undefined);}
  }
  const job=async<T,>(route:string,body?:unknown)=>{
    const start=await api<Progress>(route,'POST',body);
    setProgress(start);return watch<T>(start.id,setProgress);
  };
  async function open(p:Project,target:Page){
    setProject(p);setPage(target);setSceneIndex(0);setPreview(undefined);setPreviewStale(false);setUndo([]);setRedo([]);
    setLibrary(await Promise.all(p.media.map(id=>api<Media>('/media/'+id+'/info'))));
  }
  const create=(preset?:Preset)=>task(async()=>{
    const p=await api<Project>('/projects','POST',{name:preset?.name||'Untitled reel',prompt:preset?.prompt||'',duration:preset?.duration||15});
    await open(p,'Create Reel');await refresh();
  });
  function patch(data:Partial<Project>){
    if(!project)return;
    setUndo(old=>[...old.slice(-49),project]);setRedo([]);setProject({...project,...data,approved:false});setPreviewStale(true);
  }
  function history(direction:'undo'|'redo'){
    const from=direction==='undo'?undo:redo;
    if(!project||!from.length)return;
    const restored=from[from.length-1];
    if(direction==='undo'){setUndo(from.slice(0,-1));setRedo([...redo,project]);}
    else{setRedo(from.slice(0,-1));setUndo([...undo,project]);}
    setProject({...restored,approved:false});setPreviewStale(true);
    setSceneIndex(Math.max(0,Math.min(sceneIndex,restored.scenes.length-1)));
  }
  function patchScene(delta:Partial<Scene>){
    if(project)patch({scenes:project.scenes.map((scene,i)=>i===sceneIndex?{...scene,...delta}:scene)});
  }
  async function save(notify=false){
    if(!project)throw new Error('Open a project first');
    let saved=await api<Project>('/projects/'+project.id,'PUT',project);
    if(project.transcript!==undefined) saved=await api<Project>('/projects/'+project.id+'/transcript','PUT',project.transcript);
    if(notify){setProject(saved);await refresh();setNotice('Draft saved');}
    return saved;
  }
  function uploadFiles(files:File[],reference=false,narration=false){
    if(!files.length)return;
    void task(async()=>{
      const added:Media[]=[];
      for(const [index,file] of files.entries()){
        try{
          added.push(await upload(file,reference,percent=>setProgress({id:'',state:'running',stage:percent===100?'Validating '+file.name:'Uploading '+file.name,percent:(index+percent/100)*100/files.length})));
        }catch(error){setNotice(error instanceof Error?error.message:String(error));}
      }
      if(reference)setRefs(old=>[...old,...added].slice(0,3));
      else if(project){
        setLibrary(old=>[...old,...added]);
        const voice=narration?added[0]:!project.narration?added.find(item=>item.kind==='audio'):undefined;
        patch({media:[...project.media,...added.map(item=>item.id)],...(voice?{narration:voice.id,transcript:[]}: {})});
      }
    });
  }
  async function record(){
    if(recorder){recorder.stop();setRecorder(undefined);return;}
    try{
      const stream=await navigator.mediaDevices.getUserMedia({audio:true});
      const mime=MediaRecorder.isTypeSupported('audio/webm;codecs=opus')?'audio/webm;codecs=opus':'';
      const capture=new MediaRecorder(stream,mime?{mimeType:mime}:undefined);
      const chunks:Blob[]=[];
      capture.ondataavailable=e=>chunks.push(e.data);
      capture.onstop=()=>{stream.getTracks().forEach(track=>track.stop());uploadFiles([new File(chunks,'Recorded narration.'+(capture.mimeType.includes('mp4')?'m4a':'webm'),{type:capture.mimeType})],false,true);};
      capture.start();setRecorder(capture);
    }catch{setNotice('Microphone recording is unavailable or permission was denied.');}
  }
  function renderVideo(previewOnly:boolean){
    void task(async()=>{
      const saved=await save();
      const output=await job<Video>('/projects/'+saved.id+'/render?preview='+previewOnly);
      if(previewOnly){setPreview(output);setPreviewStale(false);setPage('Video Editor');}
      else{await refresh();setModal(output);setPage('Export Library');}
    });
  }
  function reorder(offset:number){
    if(!project)return;
    const next=sceneIndex+offset;
    if(next<0||next>=project.scenes.length)return;
    const scenes=[...project.scenes];
    [scenes[next],scenes[sceneIndex]]=[scenes[sceneIndex],scenes[next]];
    patch({scenes});setSceneIndex(next);
  }

  const scene=project?.scenes[sceneIndex];
  const timeline=project?.scenes.map((item,index)=>({item,start:project.scenes.slice(0,index).reduce((sum,s)=>sum+s.duration,0)}))||[];
  const duration=timeline.reduce((sum,row)=>sum+row.item.duration,0);
  const mediaOptions:[string,string][]=[['','Motion graphic'],...library.filter(item=>item.kind!=='audio').map(item=>[item.id,item.name] as [string,string])];
  const audioOptions=library.filter(item=>item.has_audio).map(item=>[item.id,item.name] as [string,string]);
  const isEditor=page==='Video Editor'||page==='Storyboard';
  const go=(target:Page)=>{setPage(target);window.scrollTo(0,0);};
  const sectionTitle=(name:string,other?:ReactNode)=><div className="section-title"><h2>{name}</h2>{other}</div>;

  return <div className="shell">
    <aside className="sidebar">
      <button className="brand" onClick={()=>go('Dashboard')}><span className="brand-mark"><Clapperboard size={21}/></span><span>ReelCraft <b>AI</b><small>VIDEO STUDIO</small></span></button>
      <div className="navigation"><small>WORKSPACE</small>{paths.map((item,index)=>{const Icon=icons[index];return <button key={item} className={page===item?'nav active':'nav'} onClick={()=>go(item)} aria-current={page===item?'page':undefined}><Icon size={18}/>{item}</button>;})}</div>
      <div className="aside-bottom"><span className={'dot '+(health?.ffmpeg?'ready':'')}/><div><strong>{health?.ffmpeg?'Local engine ready':'Local engine'}</strong><small>{health?.ffmpeg?'FFmpeg available':'Check setup and connection'}</small></div></div>
    </aside>
    <main>
      <header className="topbar"><span><span className="muted">Workspace</span> / <strong>{page}</strong></span><a href="/api/docs" target="_blank" rel="noreferrer"><Activity size={16}/> API docs</a></header>
      <motion.div key={page} className="content" inert={busy} aria-busy={busy} initial={{opacity:0,y:6}} animate={{opacity:1,y:0}} transition={{duration:.18}}>
      {page==='Dashboard'&&<>
        <div className="hero">
          <div className="hero-art" aria-hidden="true"><div className="orbit o1"/><div className="orbit o2"/><div className="orbit o3"/><div className="orbit o4"/><div className="hero-reel"><VideoIcon size={65}/></div></div>
          <div className="hero-content"><span className="eyebrow"><Sparkles size={15}/> LOCAL AI VIDEO STUDIO</span><h1>Make your next reel.</h1><p>Turn a prompt, raw footage, or a reference edit into an original short video.</p><div className="actions"><button className="primary" onClick={()=>create()} disabled={busy}><Plus size={18}/> Create New Reel</button><button className="secondary" onClick={()=>task(async()=>{await open(await api<Project>('/sample','POST'),'Storyboard');await refresh();})} disabled={busy}>Open sample project</button></div></div>
        </div>
        <div className="stats">{[[Film,projects.length,'Projects','Create Reel'],[Layers3,projects.filter(p=>!p.approved).length,'Drafts','Storyboard'],[Clapperboard,videos.length,'Completed videos','Export Library'],[FlaskConical,styles.length,'Saved styles','Style Lab']].map(([Icon,value,label,target])=>{const Glyph=Icon as typeof Film;return <button className="stat" key={String(label)} onClick={()=>go(target as Page)}><span className="stat-icon"><Glyph size={18}/></span><span><strong>{String(value)}</strong><small>{String(label)}</small></span></button>;})}</div>
        {sectionTitle('Recent projects')}
        {projects.length?<div className="grid-cards">{projects.slice(0,8).map((p,index)=><button key={p.id} className="project-card" onClick={()=>task(()=>open(p,p.scenes.length?'Storyboard':'Create Reel'))}><span className={'card-art gradient-'+index%3}><Film size={27}/></span><strong>{p.name}</strong><small>{p.ratio} · {p.approved?'Approved':'Draft'} · {new Date(p.updated).toLocaleDateString()}</small></button>)}</div>:<Empty>Start a new reel or open the sample project.</Empty>}
        {sectionTitle('Quick generation')}
        <div className="grid-cards">{presets.map((preset,index)=><button key={preset.name} className="template" disabled={busy} onClick={()=>create(preset)}><span className={'template-icon gradient-'+index}><Sparkles size={19}/></span><span><strong>{preset.name}</strong><small>{preset.duration}s · Vertical template</small></span><Plus size={15}/></button>)}</div>
        {sectionTitle('Completed videos',<button onClick={()=>go('Export Library')}>View library</button>)}
        <div className="grid-cards">{videos.slice(0,3).map(video=><button className="template" key={video.id} onClick={()=>setModal(video)}><Film size={19}/><span><strong>{video.name}</strong><small>{seconds(video.duration)}</small></span></button>)}</div>
        {sectionTitle('Saved editing styles',<button onClick={()=>go('Style Lab')}>Open Style Lab</button>)}
        {styles.length?<div className="grid-cards">{styles.slice(0,4).map(item=><button className="template" key={item.id} onClick={()=>{setStyle(item);go('Style Lab');}}><FlaskConical size={19}/><span><strong>{item.name}</strong><small>{item.ratio} · {item.pace}</small></span></button>)}</div>:<Empty>Analyze reference reels to save an editing style.</Empty>}
      </>}

      {page==='Create Reel'&&<>
        <div className="page-title"><div><h1>Create Reel</h1><p>Choose your inputs and generate a scene-by-scene storyboard.</p></div>{project&&<button onClick={()=>task(()=>save(true).then(()=>{}))} disabled={busy}>Save draft</button>}</div>
        {!project?<button className="primary" onClick={()=>create()} disabled={busy}><Plus size={17}/> Create New Reel</button>:<div className="two-col">
          <section className="panel stack"><h2>Creative brief</h2>
            <Field label="Project name"><input value={project.name} maxLength={100} onChange={e=>patch({name:e.target.value})}/></Field>
            <Field label="Topic or detailed prompt"><textarea rows={5} maxLength={4000} placeholder="Describe the hook, main idea, and tone…" value={project.prompt} onChange={e=>patch({prompt:e.target.value})}/></Field>
            <Drop label="Add footage, images, or audio" accept="video/*,image/*,audio/*" onFiles={uploadFiles}/>
            <div className="media-list">{library.map(item=><div key={item.id}><Film size={14}/><span>{item.name}</span><button aria-label={'Remove '+item.name} onClick={()=>{setLibrary(library.filter(m=>m.id!==item.id));patch({media:project.media.filter(id=>id!==item.id),narration:project.narration===item.id?'':project.narration,music_media:project.music_media===item.id?'':project.music_media,scenes:project.scenes.map(s=>s.media===item.id?{...s,media:''}:s)});}}><X size={14}/></button></div>)}</div>
            <div className="actions"><button onClick={()=>void record()} disabled={busy}><AudioLines size={17}/>{recorder?'Stop recording':'Record narration'}</button><button onClick={()=>go('Style Lab')}><FlaskConical size={17}/> Upload reference reels</button></div>
          </section>
          <section className="panel stack"><h2>Video settings</h2>
            <Field label="Saved editing style"><Select value={project.style} onChange={id=>{const picked=styles.find(s=>s.id===id);patch(picked?{style:id,ratio:picked.ratio,duration:picked.target_duration,caption_style:picked.caption_style,caption_position:picked.caption_position,caption_font:picked.caption_font}:{style:''});}} items={ [['','Studio default'],...styles.map(s=>[s.id||'',s.name] as [string,string])]}/></Field>
            <div className="form-row"><Field label="Duration (seconds)"><input type="number" min={1} max={180} value={project.duration} onChange={e=>patch({duration:e.target.valueAsNumber||1})}/></Field><Field label="Aspect ratio"><Select value={project.ratio} onChange={ratio=>patch({ratio})} items={ratios}/></Field></div>
            <Field label="Caption style"><Select value={project.caption_style} onChange={caption_style=>patch({caption_style})} items={captions}/></Field>
            <Field label="Voiceover voice"><Select value={project.voice} onChange={voice=>patch({voice})} items={ [['','No synthetic voice'],...(health?.voices||[])]}/></Field>
            {!health?.voices.length&&<small>Install a Piper voice to enable synthetic narration.</small>}
            <Field label="Uploaded narration"><Select value={project.narration} onChange={narration=>patch({narration,transcript:[]})} items={ [['','None'],...audioOptions]}/></Field>
            <Field label="Background track"><Select value={project.music_media} onChange={music_media=>patch({music_media})} items={ [['','Original synth loop'],...audioOptions]}/></Field>
            <div className="actions"><label className="toggle"><input type="checkbox" checked={project.music} onChange={e=>patch({music:e.target.checked})}/> Music</label><label className="toggle"><input type="checkbox" checked={project.animations} onChange={e=>patch({animations:e.target.checked})}/> Animations</label></div>
            <button className="primary" disabled={busy||!!recorder} onClick={()=>task(async()=>{const saved=await save();const result=await job<Project&{source:string}>('/projects/'+saved.id+'/storyboard');const updated=await api<Project>('/projects/'+saved.id,'PUT',result);setProject(updated);setSceneIndex(0);setPreview(undefined);setUndo([]);setRedo([]);go('Storyboard');await refresh();setNotice('Storyboard generated with '+result.source);})}><Sparkles size={17}/> Generate storyboard</button>
          </section>
        </div>}
      </>}

      {page==='Style Lab'&&<>
        <div className="page-title"><div><h1>Style Lab</h1><p>Measure the cuts, palette, and pace of two or three references.</p></div><button onClick={()=>setStyle({...blankStyle})}><Plus size={17}/> Manual style</button></div>
        <div className="two-col"><section className="panel stack"><h2>Reference reels</h2><Field label="Style name"><input value={referenceName} onChange={e=>setReferenceName(e.target.value)} maxLength={100}/></Field>
        <Drop label="Add reference videos" accept="video/*" onFiles={files=>uploadFiles(files.slice(0,3-refs.length),true)}/>
        <div className="media-list">{refs.map(item=><div key={item.id}><Film size={14}/><span>{item.name}</span><button aria-label={'Remove '+item.name} onClick={()=>setRefs(refs.filter(r=>r.id!==item.id))}><X size={14}/></button></div>)}</div>
        <button className="primary" disabled={busy||refs.length<2} onClick={()=>task(async()=>setStyle(await job<Style>('/styles/analyze',{name:referenceName,references:refs.map(r=>r.id)})))}><FlaskConical size={17}/> Analyze references</button>
        <h2>Saved styles</h2>{styles.length?styles.map(item=><button key={item.id} onClick={()=>setStyle(item)}>{item.name} · {item.ratio}</button>):<small>No saved styles yet.</small>}
        </section><section className="panel stack"><h2>Master Style Sheet</h2>{style?<StyleFields style={style} setStyle={setStyle} busy={busy}
          save={()=>task(async()=>{const next=await api<Style>('/styles'+(style.id?'/'+style.id:''),style.id?'PUT':'POST',style);setStyle(next);await refresh();setNotice('Style saved');})}
          remove={()=>task(async()=>{if(!style.id||!window.confirm('Delete this saved style?'))return;await api('/styles/'+style.id,'DELETE');setStyle(undefined);await refresh();})}/>:<Empty>Analyze reels or create a manual style to begin.</Empty>}</section></div>
      </>}

      {isEditor&&<>
        <div className="page-title"><div><h1>{page}</h1><p>{project?.name||'Open a project to edit its scenes.'}{project&&' · '+seconds(duration)}</p></div>
          {project&&<div className="actions"><button title="Undo" aria-label="Undo" disabled={!undo.length||busy} onClick={()=>history('undo')}><Undo2 size={16}/></button><button title="Redo" aria-label="Redo" disabled={!redo.length||busy} onClick={()=>history('redo')}><Redo2 size={16}/></button><button disabled={busy} onClick={()=>task(()=>save(true).then(()=>{}))}>Save draft</button><button disabled={busy||!scene} onClick={()=>renderVideo(true)}>Render preview</button><button className="primary" disabled={busy||!project.approved} onClick={()=>renderVideo(false)}><Download size={16}/> Export MP4</button></div>}
        </div>
        {!project?<div className="panel stack">{projects.length?projects.map(p=><button key={p.id} onClick={()=>task(()=>open(p,page))}>{p.name}</button>):<Empty>Create a reel to open the editor.</Empty>}</div>:<>
        <div className={'editing '+(page==='Storyboard'?'story-mode':'')}>
          <section className="panel stack scene-list"><h2>Scenes</h2>{timeline.map(({item,start},index)=><button className={index===sceneIndex?'chosen':''} onClick={()=>{setSceneIndex(index);if(player.current)player.current.currentTime=start;}} key={index}><strong>{index+1}. {item.script.slice(0,34)||'Untitled scene'}</strong><small>{seconds(start)} to {seconds(start+item.duration)}</small></button>)}
          <button disabled={busy||project.scenes.length>=60} onClick={()=>{patch({scenes:[...project.scenes,{...blankScene}]});setSceneIndex(project.scenes.length);}}><Plus size={16}/> Add scene</button>
          <h2>Media</h2>{library.map(item=><button key={item.id} disabled={!scene||item.kind==='audio'} onClick={()=>patchScene({media:item.id})}>{item.name}</button>)}
          </section>
          {page==='Video Editor'&&<section className="panel preview"><h2>Program preview</h2>
            {preview?<><video ref={player} controls src={url(preview.id)} key={preview.id} style={{aspectRatio:project.ratio.replace(':','/')}}/>{previewStale&&<small>Edits pending. Render preview to see the current cut.</small>}</>:<div className="monitor" style={{aspectRatio:project.ratio.replace(':','/')}}>{scene?.media&&library.find(m=>m.id===scene.media)?.kind==='image'?<img src={'/api/media/'+scene.media} alt="Selected scene media"/>:<><Clapperboard size={38}/><strong>{scene?.script||'Program monitor'}</strong></>}<small>{scene?.caption||'Render a preview to play the timeline.'}</small></div>}
          </section>}
          <section className="panel stack properties"><h2>{scene?'Scene '+(sceneIndex+1):'Scene properties'}</h2>{scene&&<>
            <div className="form-row"><Field label="Duration (s)"><input type="number" min=".5" max="120" step=".1" value={scene.duration} onChange={e=>patchScene({duration:e.target.valueAsNumber||.5})}/></Field><Field label="Source trim (s)"><input type="number" min="0" step=".1" value={scene.trim} onChange={e=>patchScene({trim:e.target.valueAsNumber||0})}/></Field></div>
            <Field label="Script and title"><textarea rows={2} value={scene.script} onChange={e=>patchScene({script:e.target.value})}/></Field>
            <Field label="Visual description"><textarea rows={2} value={scene.visual} onChange={e=>patchScene({visual:e.target.value})}/></Field>
            <Field label="Selected media"><Select value={scene.media} onChange={media=>patchScene({media,trim:0})} items={mediaOptions}/></Field>
            <Field label="Caption text"><textarea rows={2} value={scene.caption} onChange={e=>patchScene({caption:e.target.value})}/></Field>
            <div className="form-row"><Field label="Animation"><Select value={scene.animation} onChange={animation=>patchScene({animation})} items={animations}/></Field><Field label="Transition"><Select value={scene.transition} onChange={transition=>patchScene({transition})} items={transitions}/></Field></div>
            <Field label="Audio instructions"><input value={scene.audio} onChange={e=>patchScene({audio:e.target.value})}/></Field>
            <div className="actions"><button disabled={sceneIndex===0} onClick={()=>reorder(-1)}>Move earlier</button><button disabled={sceneIndex===project.scenes.length-1} onClick={()=>reorder(1)}>Move later</button><button aria-label="Delete scene" onClick={()=>{patch({scenes:project.scenes.filter((_,i)=>i!==sceneIndex)});setSceneIndex(Math.max(0,sceneIndex-1));}}><Trash2 size={16}/></button></div>
            <button disabled={busy} onClick={()=>task(async()=>{await save();patchScene(await api<Scene>('/projects/'+project.id+'/scenes/'+sceneIndex+'/regenerate','POST'));})}><Sparkles size={16}/> Regenerate scene</button>
          </>}</section>
        </div>
        <section className="panel timeline"><div className="section-title"><h2>Timeline</h2><small>{seconds(duration)} · 30 FPS</small></div>
          {[[Film,'Video'],[AudioLines,'Audio'],[Captions,'Captions']].map(([Icon,label],track)=>{const Glyph=Icon as typeof Film;return <div className={'track track-'+track} key={String(label)}><span><Glyph size={16}/>{String(label)}</span><div>{timeline.map(({item,start},index)=><button title={track===0?item.script:track===1?'Audio instructions: '+item.audio:item.caption} key={index} style={{flex:item.duration}} onClick={()=>{setSceneIndex(index);if(player.current)player.current.currentTime=start;}}>{track===0?(item.script||'Scene '+(index+1)):track===1?(project.narration?'Narration':project.voice?'Voiceover':project.music?'Music':'Source / silence'):(item.caption||'No caption')}</button>)}</div></div>;})}
        </section>
        <div className="two-col">
          <section className="panel stack"><h2>Captions</h2><div className="form-row"><Field label="Preset"><Select value={project.caption_style} onChange={caption_style=>patch({caption_style})} items={captions}/></Field><Field label="Position"><Select value={project.caption_position} onChange={caption_position=>patch({caption_position})} items={positions}/></Field></div>
            <div className="form-row"><Field label="Font size"><input type="number" min={18} max={150} value={project.caption_size} onChange={e=>patch({caption_size:e.target.valueAsNumber||18})}/></Field><Field label="Text color"><input type="color" value={project.caption_color} onChange={e=>patch({caption_color:e.target.value})}/></Field></div>
            <Field label="Caption font"><Select value={project.caption_font||'Arial'} onChange={caption_font=>patch({caption_font})} items={fonts}/></Field>
            <Field label="Transcription language"><Select value={lang} onChange={setLang} items={ [['en','English'],['hi','Hindi'],['te','Telugu']]}/></Field>
            <button disabled={busy||!project.narration||!health?.whisper} onClick={()=>task(async()=>{const transcript=await job<Cue[]>('/captions',{media:project.narration,language:lang});patch({transcript});})}><Captions size={17}/> Transcribe uploaded narration</button>
            {!health?.whisper&&<small>Configure a local Faster-Whisper model to enable transcription.</small>}
            {project.transcript?.map((cue,index)=><Field key={index} label={seconds(cue.start)+' to '+seconds(cue.end)}><input value={cue.text} onChange={e=>patch({transcript:project.transcript?.map((c,i)=>i===index?{...c,text:e.target.value,words:[]}:c)})}/></Field>)}
          </section>
          <section className="panel stack"><h2>Audio and approval</h2>
            <Field label={'Music volume · '+Math.round(project.music_volume*100)+'%'}><input type="range" min="0" max="1" step=".01" value={project.music_volume} onChange={e=>patch({music_volume:e.target.valueAsNumber})}/></Field>
            <Field label={'Voiceover volume · '+Math.round(project.voice_volume*100)+'%'}><input type="range" min="0" max="2" step=".01" value={project.voice_volume} onChange={e=>patch({voice_volume:e.target.valueAsNumber})}/></Field>
            <button className={project.approved?'approved':'primary'} disabled={busy||!scene||project.approved} onClick={()=>task(async()=>{const saved=await save();setProject(await api<Project>('/projects/'+saved.id+'/approve','POST'));await refresh();setNotice('Storyboard approved for export');})}><Check size={16}/>{project.approved?'Approved':'Approve storyboard'}</button>
          </section>
        </div></>}
      </>}

      {page==='Export Library'&&<>
        <div className="page-title"><div><h1>Export Library</h1><p>Preview, download, and regenerate completed videos.</p></div></div>
        {videos.length?<div className="export-grid">{videos.map(video=><article className="panel export-card" key={video.id}>
          <button className="thumbnail" onClick={()=>setModal(video)} aria-label={'Preview '+video.name}><img src={url(video.id,'jpg')} alt=""/><span><VideoIcon size={18}/> Preview</span></button>
          <div className="export-info"><h2>{video.name}</h2><small>{seconds(video.duration)} · {video.width} × {video.height} · {new Date(video.updated).toLocaleDateString()}</small>
          <div className="actions"><a className="button" href={url(video.id)+'?download=true'}><Download size={16}/> MP4</a><a className="button" href={url(video.id,'srt')+'?download=true'}>SRT</a>
          {video.project&&<><button disabled={busy} onClick={()=>task(async()=>{setModal(await job<Video>('/exports/'+video.id+'/regenerate'));await refresh();})}>Regenerate</button><button aria-label={'Delete '+video.name} disabled={busy} onClick={()=>task(async()=>{if(window.confirm('Delete this exported video?')){await api('/exports/'+video.id,'DELETE');await refresh();}})}><Trash2 size={16}/></button></>}</div></div>
        </article>)}</div>:<Empty>Approved videos will appear here after export.</Empty>}
      </>}
      </motion.div>
    </main>
    {progress&&<div className="job" role="status"><div><strong>{progress.stage}</strong><span>{Math.round(progress.percent)}%</span></div><progress max="100" value={progress.percent}/>{progress.id&&<button onClick={()=>void api('/jobs/'+progress.id,'DELETE').catch(e=>setNotice(e.message))}>Cancel job</button>}</div>}
    {notice&&<div className="toast" role="status"><span>{notice}</span><button aria-label="Dismiss message" onClick={()=>setNotice('')}><X size={16}/></button></div>}
    {modal&&<dialog open className="modal" aria-label={modal.name} onKeyDown={e=>{if(e.key==='Escape')setModal(undefined);}}><div><h2>{modal.name}</h2><button aria-label="Close preview" onClick={()=>setModal(undefined)} autoFocus><X size={20}/></button></div><video controls src={url(modal.id)} autoPlay/><a className="button primary" href={url(modal.id)+'?download=true'}><Download size={16}/> Download MP4</a></dialog>}
  </div>;
}

function StyleFields({style,setStyle,save,remove,busy}:{style:Style;setStyle:(s:Style)=>void;save:()=>void;remove:()=>void;busy:boolean}){
  const patch=(data:Partial<Style>)=>setStyle({...style,...data});
  const download=()=>{
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(style,null,2)],{type:'application/json'}));link.download='master-style.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
  return <>
    <Field label="Style name"><input value={style.name} onChange={e=>patch({name:e.target.value})}/></Field>
    <div className="form-row"><Field label="Aspect ratio"><Select value={style.ratio} onChange={ratio=>patch({ratio})} items={ratios}/></Field><Field label="Target duration (s)"><input type="number" min="1" max="180" value={style.target_duration} onChange={e=>patch({target_duration:e.target.valueAsNumber||1})}/></Field></div>
    <div className="palette">{style.palette.map((color,i)=><input aria-label={'Palette color '+(i+1)} key={i} type="color" value={color} onChange={e=>patch({palette:style.palette.map((c,j)=>i===j?e.target.value:c)})}/>)}</div>
    <Field label="Typography notes"><input value={style.typography} onChange={e=>patch({typography:e.target.value})}/></Field>
    <Field label="Caption font"><Select value={style.caption_font||'Arial'} onChange={caption_font=>patch({caption_font})} items={fonts}/></Field>
    <div className="form-row"><Field label="Caption preset"><Select value={style.caption_style} onChange={caption_style=>patch({caption_style})} items={captions}/></Field><Field label="Caption position"><Select value={style.caption_position} onChange={caption_position=>patch({caption_position})} items={positions}/></Field></div>
    <div className="form-row"><Field label="Preferred transition"><Select value={style.transition} onChange={transition=>patch({transition})} items={transitions}/></Field><Field label="Preferred animation"><Select value={style.animation} onChange={animation=>patch({animation})} items={animations}/></Field></div>
    <div className="form-row"><Field label="Average shot (s)"><input type="number" min=".5" max="120" step=".1" value={style.average_scene_duration} onChange={e=>patch({average_scene_duration:e.target.valueAsNumber||.5})}/></Field><Field label="Editing pace"><Select value={style.pace} onChange={pace=>patch({pace})} items={['fast','moderate','slow']}/></Field></div>
    <Field label="Intro notes"><input value={style.intro} onChange={e=>patch({intro:e.target.value})}/></Field>
    <Field label="Outro notes"><input value={style.outro} onChange={e=>patch({outro:e.target.value})}/></Field>
    {style.measured.length>0&&<details><summary>Reference measurements and confidence</summary><p>Tempo is estimated. Typography, text animations, caption position, and transition types require manual review.</p><pre>{JSON.stringify({measurements:style.measured,confidence:style.confidence},null,2)}</pre></details>}
    <div className="actions"><button className="primary" disabled={busy} onClick={save}>Save style</button><button onClick={download}><Download size={16}/> JSON</button>{style.id&&<button disabled={busy} onClick={remove}><Trash2 size={16}/> Delete</button>}</div>
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
