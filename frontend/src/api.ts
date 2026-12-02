export type Scene = {duration:number;script:string;visual:string;media:string;caption:string;animation:string;transition:string;audio:string;trim:number};
export type Project = {id:string;name:string;prompt:string;duration:number;ratio:string;caption_style:string;caption_position:string;caption_size:number;caption_color:string;caption_font:string;style:string;voice:string;narration:string;music_media:string;music:boolean;animations:boolean;music_volume:number;voice_volume:number;media:string[];scenes:Scene[];approved:boolean;transcript?:Cue[];updated:string};
export type Cue = {start:number;end:number;text:string;words:{start:number;end:number;text:string}[]};
export type Media = {id:string;name:string;kind:string;has_audio:boolean;duration:number};
export type Video = {id:string;name:string;duration:number;width:number;height:number;updated:string;project?:string};
export type Style = {id?:string;name:string;ratio:string;target_duration:number;palette:string[];typography:string;caption_style:string;caption_position:string;caption_font:string;average_scene_duration:number;transition:string;animation:string;pace:string;audio:Record<string,unknown>;intro:string;outro:string;measured:Record<string,unknown>[];confidence:Record<string,number|null>};
export type Preset = {name:string;prompt:string;duration:number};
export type Health = {ffmpeg:boolean;ffprobe:boolean;voices:string[];ollama:boolean;whisper:boolean;scenedetect:boolean};
export type Progress = {id:string;state:string;percent:number;stage:string;error?:string;result?:unknown};

export async function api<T>(url:string, method='GET', body?:unknown):Promise<T>{
  const response=await fetch('/api'+url,{method, ...(body === undefined ? {} : {headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
  if(response.status===204) return undefined as T;
  const data=await response.json();
  if(!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map((error:{msg:string})=>error.msg).join('; ') : data.detail || 'Request failed');
  return data;
}

export function upload(file:File, reference:boolean, progress:(p:number)=>void):Promise<Media>{
  return new Promise((resolve,reject)=>{
    const request=new XMLHttpRequest();
    request.open('POST','/api/media?reference='+reference);
    request.responseType='json';
    request.upload.onprogress=event=>{if(event.lengthComputable)progress(event.loaded/event.total*100);};
    request.onload=()=>request.status===201 ? resolve(request.response) : reject(new Error(request.response?.detail || 'Upload failed'));
    request.onerror=()=>reject(new Error('Could not connect to the local server'));
    const form=new FormData();
    form.append('file',file);
    request.send(form);
  });
}

export function watch<T>(id:string, receive:(p:Progress)=>void):Promise<T>{
  return new Promise((resolve,reject)=>{
    const events=new EventSource('/api/jobs/'+id+'/events');
    events.onmessage=event=>{
      const progress:Progress=JSON.parse(event.data);
      receive(progress);
      if (['done','failed','cancelled'].includes(progress.state)){
        events.close();
        if(progress.state==='done')resolve(progress.result as T);
        else reject(new Error(progress.error || 'Job cancelled'));
      }
    };
    events.onerror=()=>{
      events.close();
      api<Progress>('/jobs/'+id).then(status=>{
        receive(status);
        if(status.state==='done') resolve(status.result as T);
        else reject(new Error(status.error || 'Connection to job progress was interrupted'));
      },reject);
    };
  });
}
