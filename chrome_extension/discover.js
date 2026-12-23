"use strict";
// Self-contained, injected only on explicit action or scan of the selected tab.
function discoverPage(){
  const list=[],byUrl=new Map(),groups=new Map();
  let skippedVariants=0;
  const abs=u=>{if(typeof u!=="string"||!u.trim())return null;
    try{const x=new URL(u,location.href);if(!/^https?:$/.test(x.protocol)||x.username||x.password)return null;
      x.hash="";return x.href;}catch{return null;}};
  const page=abs(location.href);
  const direct=u=>/\.(mp4|ts|m3u8|mpd|webm|mov|mkv|flv)(?:$|\?)/i.test(u||"");
  const videoPage=u=>{
    try{const x=new URL(u);
      return /(?:^|\/)(?:watch|video|videos|clip|media|v)(?:[\/_-][^/?#]+)(?:$|\/)/i.test(x.pathname)
        ||(/\/(?:watch|video|v)\/?$/i.test(x.pathname)&&["v","id","video","video_id"].some(k=>x.searchParams.has(k)));
    }catch{return false;}
  };
  const clean=s=>String(s||"").replace(/\s+/g," ").trim();
  const textOf=el=>clean(el?.textContent);
  // Rendered anywhere in the document (including below the viewport), not merely present in the DOM.
  function rendered(el){
    if(!el)return false;
    for(let n=el;n;n=n.parentElement){
      const style=getComputedStyle(n);
      if(n.hidden||n.getAttribute("aria-hidden")==="true"||style.display==="none"||
         style.visibility==="hidden"||style.visibility==="collapse"||style.contentVisibility==="hidden"||
         Number(style.opacity)===0)return false;
    }
    const hasBox=n=>[...n.getClientRects()].some(r=>r.width>0&&r.height>0);
    return hasBox(el)||[...el.querySelectorAll("img,picture,video,span")].some(hasBox);
  }
  const formatLabel=s=>{
    s=clean(s);
    // Standalone quality/codec/download controls, not genuine video titles.
    if(!/^(?:(?:download|pobierz|ściągnij|herunterladen)\s*)?(?:[.\s]*(?:mp4|mpeg-?ts|ts|webm|mkv|mov|hls|dash|m3u8))\b/i.test(s))return false;
    const remainder=s.replace(/\b(?:download|pobierz|ściągnij|herunterladen|mp4|mpeg-?ts|ts|webm|mkv|mov|hls|dash|m3u8|av1|h\.?26[45]|hevc|avc|vp[89]|aac|mp3|hd|fullhd|uhd|sd|kbps|mbps|kb|mb|gb|kib|mib|gib|p|k|fps|x264|x265)\b/gi,"")
      .replace(/\d+(?:[.,]\d+)?(?:p|k|x\d+)?/gi,"").replace(/[\s()[\]{}.,:;|\/_+–—-]+/g,"");
    return !remainder;
  };
  const variantControl=(a,href)=>{
    const label=clean(a.getAttribute("title")||a.getAttribute("aria-label")||textOf(a));
    const altLabels=[label,textOf(a),a.getAttribute("aria-label")||""];
    if(altLabels.some(formatLabel))return true;
    const downloadPath=/(?:^|\/)(?:download|downloads|getfile|file-download|download-video)(?:[\/_-]|$)/i.test(new URL(href).pathname);
    const qualityLabel=/\b(?:240|360|480|720|1080|1440|2160|4320)p\b/i.test(label);
    const codecLabel=/\b(?:mp4|mpeg-?ts|webm|av1|h\.?26[45]|hevc)\b/i.test(label);
    const block=a.closest('[class*="download" i],[id*="download" i],[class*="quality" i],[id*="quality" i],[class*="format" i],[id*="format" i]');
    const hasOwnCover=!!a.querySelector("img,picture,video");
    return !hasOwnCover&&((downloadPath||a.hasAttribute("download"))&&(qualityLabel||codecLabel||/^\s*(download|pobierz|ściągnij)\b/i.test(label))
       ||!!block&&qualityLabel&&codecLabel);
  };
  const firstSrcset=value=>typeof value==="string"?value.trim().split(",")[0]?.trim().split(/\s+/)[0]:null;
  const previewURL=u=>{const x=abs(u);return x&&!direct(x)?x:null;};
  const visualSelector='img,picture,video,[data-thumbnail],[data-thumb],[data-poster],[data-bg],[data-background],[class*="thumb" i],[class*="poster" i],[class*="preview" i],[style*="background"]';
  const thumbnailOf=el=>{
    if(!el)return null;
    const imgs=el.matches?.("img")?[el]:[...el.querySelectorAll?.("img")||[]].slice(0,8);
    const videos=el.matches?.("video")?[el]:[...el.querySelectorAll?.("video")||[]].slice(0,3);
    const imageOptions=[];
    for(const im of imgs){
      for(const k of ["data-src","data-lazy-src","data-original","data-url","data-thumb","data-thumbnail","data-lazy","data-image","data-img","data-preview"])imageOptions.push(im.getAttribute(k));
      imageOptions.push(firstSrcset(im.getAttribute("data-srcset")),firstSrcset(im.getAttribute("srcset")),im.currentSrc,im.getAttribute("src"));
    }
    for(const v of videos)imageOptions.push(v.getAttribute("data-poster"),v.poster);
    for(const pic of [...el.querySelectorAll?.("picture source")||[]].slice(0,4))
      imageOptions.push(firstSrcset(pic.getAttribute("data-srcset")),firstSrcset(pic.getAttribute("srcset")));
    for(const n of [el,...[...el.querySelectorAll?.(visualSelector)||[]].slice(0,12)]){
      for(const k of ["data-thumbnail","data-thumb","data-poster","data-bg","data-background","data-image","data-preview"])imageOptions.push(n.getAttribute?.(k));
      const bgs=[n.style?.backgroundImage];
      if(n.matches?.('[class*="thumb" i],[class*="poster" i],[class*="preview" i],[style*="background"]'))
        bgs.push(getComputedStyle(n).backgroundImage);
      for(const bg of bgs)imageOptions.push(bg?.match(/url\(["']?([^"')]+)["']?\)/)?.[1]);
    }
    return imageOptions.map(previewURL).find(Boolean)||null;
  };
  const durationOf=el=>textOf(el).match(/\b\d{1,2}:\d{2}(?::\d{2})?\b/)?.[0]||"";
  const qualityOf=el=>textOf(el).match(/\b(?:240|360|480|720|1080|1440|2160|4320)p\b/i)?.[0]||"";
  function titleOf(el,fallback=""){
    const values=[el?.getAttribute("title"),el?.getAttribute("aria-label"),el?.querySelector("img")?.alt,textOf(el),fallback];
    return values.map(clean).find(t=>t&&!formatLabel(t)&&!/^\d{1,2}:\d{2}(?::\d{2})?$/.test(t))?.slice(0,300)||"Film";
  }
  function add(urls,title,main,thumbnail="",duration="",labelQuality="",visible=true){
    urls=[...new Set(urls.map(abs).filter(Boolean))].slice(0,12);
    if(!urls.length)return;
    const existing=urls.map(u=>byUrl.get(u)).find(Boolean);
    if(existing){
      existing.urls=[...new Set([...existing.urls,...urls])].slice(0,12);
      existing.urls.forEach(u=>byUrl.set(u,existing));
      if(!existing.thumbnail)existing.thumbnail=thumbnail;
      existing.visible=existing.visible||visible;
      return;
    }
    if(list.length>=50)return;
    const item={urls,title:clean(title||"Film").slice(0,300),main,thumbnail,duration,labelQuality,visible,checked:true};
    urls.forEach(u=>byUrl.set(u,item));list.push(item);
  }
  const sourcesOf=v=>v?[v.currentSrc,v.src,v.getAttribute("data-src"),...[...v.querySelectorAll("source")].flatMap(s=>[s.src,s.getAttribute("data-src")])]:[];
  // Thumbnail autoplay previews embedded in links are not separate full films.
  const videos=[...document.querySelectorAll("video")].filter(v=>{
    const a=v.closest("a[href]");
    return !a||!videoPage(abs(a.href));
  });
  const og=[...document.querySelectorAll('meta[property="og:video"],meta[property="og:video:url"],meta[property="og:video:secure_url"]')].map(e=>e.content);
  const ogImage=previewURL(document.querySelector('meta[property="og:image"],meta[property="og:image:secure_url"],meta[name="twitter:image"]')?.content)||previewURL(document.querySelector('link[rel="image_src"]')?.href);
  if(videos.length<=1){
    const v=videos[0];
    add([page,...sourcesOf(v),...og],document.title,true,thumbnailOf(v)||ogImage);
  }else{
    videos.sort((a,b)=>Number(rendered(b))-Number(rendered(a)));
    videos.forEach((v,i)=>add(i===0?[page,...sourcesOf(v),...og]:sourcesOf(v),i===0?document.title:titleOf(v,"Wideo "+(i+1)),i===0,thumbnailOf(v)||(i===0?ogImage:null),"","",rendered(v)));
    if(!list.length)add([page,...og],document.title,true,ogImage);
  }
  // Aggregate thumbnail link and title link with the same destination.
  for(const a of document.querySelectorAll("a[href]")){
    const href=abs(a.href);
    if(!href||href===page||byUrl.has(href))continue;
    if(variantControl(a,href)){skippedVariants++;continue;}
    if(!groups.has(href))groups.set(href,[]);
    groups.get(href).push(a);
  }
  const cardSelector='article,li,[itemtype*="VideoObject"],[data-video-id],[class*="video-card" i],[class*="video-item" i],[class*="related-video" i],[class*="recommend" i],[class*="video-thumb" i],[class*="thumbnail" i]';
  const cardCache=new WeakMap();
  function mediaDestinations(node){
    if(cardCache.has(node))return cardCache.get(node);
    const dest=new Set();
    for(const a of node.querySelectorAll("a[href]")){
      const h=abs(a.href);
      if(h&&(videoPage(h)||direct(h))&&!variantControl(a,h))dest.add(h);
      if(dest.size>1)break;
    }
    cardCache.set(node,dest);return dest;
  }
  function findCard(a,href){
    // Find a small shared ancestor with a thumbnail and just this video destination.
    let node=a.parentElement;
    for(let i=0;node&&i<5;i++,node=node.parentElement){
      if(node.matches("body,main,section,nav,header,footer,ul,ol,[role=list]"))break;
      if(node.querySelectorAll("a[href]").length>24)break;
      const dest=mediaDestinations(node);
      const hasVisual=!!node.querySelector(visualSelector)||node.matches(visualSelector);
      if(dest.size===1&&dest.has(href)&&(hasVisual||node.matches(cardSelector)))return node;
    }
    return null;
  }
  const rankedGroups=[...groups].map(([href,anchors])=>({href,anchors,visible:anchors.some(rendered)}))
    .sort((a,b)=>Number(b.visible)-Number(a.visible));
  for(const {href,anchors,visible} of rankedGroups){
    if(list.length>=50)break;
    if(anchors.every(a=>a.closest("nav,footer,header")&&!a.querySelector(visualSelector)))continue;
    const explicit=direct(href), videoLink=videoPage(href);
    if(!explicit&&!videoLink&&!anchors.some(a=>a.closest('[itemtype*="VideoObject"]')))continue;
    const cards=[...new Set(anchors.map(a=>findCard(a,href)).filter(Boolean))];
    const cover=[...anchors,...cards].map(thumbnailOf).find(Boolean)||null;
    const duration=[...anchors,...cards].map(durationOf).find(Boolean)||"";
    const quality=[...anchors,...cards].map(qualityOf).find(Boolean)||"";
    const known=cards.some(c=>c.matches('[itemtype*="VideoObject"],[data-video-id]'));
    // Direct standalone media files are allowed; video-page links need visual/card evidence.
    if(!explicit&&!(cover||duration||known||cards.some(c=>c.matches(cardSelector))))continue;
    const names=anchors.map(a=>titleOf(a)).filter(t=>t!=="Film");
    const title=names.find(t=>t.length>3&&!/^(?:watch|play|odtwórz|video|film)$/i.test(t))
      ||cards.map(c=>titleOf(c)).find(t=>t!=="Film")||new URL(href).pathname;
    add([href],title,false,cover,duration,quality,visible);
  }
  list.sort((a,b)=>Number(b.main)-Number(a.main)||Number(b.visible)-Number(a.visible));
  return {items:list,skippedVariants};
}
