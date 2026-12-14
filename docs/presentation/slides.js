// 발표 자료를 교체할 때 아래 설정만 수정하면 됩니다.
const media = {
  video: 'assets/demo.mp4',
  poster: 'assets/title.png',
  members: ''  // 이름과 학번, 역할을 한 줄씩 입력
};
const $ = selector => document.querySelector(selector);
const slides = [...document.querySelectorAll('#deck > section')];
const number = n => String(n).padStart(2,'0');
let index = 0;
$('#members').textContent = media.members;

function setCapture(src) {
  const image = new Image();
  image.className = 'capture';
  image.alt = 'Hand Beat 화면 캡처';
  image.onload = () => {
    media.poster = src;
    const video = $('#demo-media video');
    if (video) video.poster = src;
    else $('#demo-media').replaceChildren(image);
  };
  image.src = src;
}
function setMovie(src) {
  const player = document.createElement('video');
  player.controls = true;
  player.playsInline = true;
  player.preload = 'metadata';
  if (media.poster) player.poster = media.poster;
  player.setAttribute('aria-label','실제 플레이 영상');
  player.onloadedmetadata = () => {
    if (player.videoWidth === 1282 && player.videoHeight === 992) {
      // 이 녹화에서 창 제목 표시줄을 제외한 게임 영역은 (1, 31)에서 시작한다.
      player.addEventListener('playing',()=>player.classList.add('game-window'));
    }
    $('#demo-media video')?.pause();
    $('#demo-media').replaceChildren(player);
    document.querySelectorAll('[data-seek]').forEach(btn=>{
      btn.disabled = src !== media.video || Number(btn.dataset.seek) >= player.duration;
    });
  };
  player.src = src;
}
if (media.poster) setCapture(media.poster);
if (media.video) setMovie(media.video);
document.querySelectorAll('[data-seek]').forEach(btn=>{
  btn.onclick = () => {
    const player = $('#demo-media video');
    if (!player) return;
    player.currentTime = Number(btn.dataset.seek);
    player.play().catch(()=>player.focus());
  };
});
window.addEventListener('dragover',e=>e.preventDefault());
window.addEventListener('drop',e=>{
  e.preventDefault();
  for (const file of e.dataTransfer.files) {
    if (file.type.startsWith('image/')) setCapture(URL.createObjectURL(file));
    if (file.type.startsWith('video/')) setMovie(URL.createObjectURL(file));
  }
});

slides.forEach((s,i)=>{
  s.id = 'slide-'+number(i+1);
  const title = s.querySelector('h1 img')?.alt || s.querySelector('h1,h2').textContent;
  s.setAttribute('aria-label', (i+1)+'장 '+title);
  s.querySelector('aside').dataset.label = '발표자 노트'+(s.dataset.time?' · '+s.dataset.time+'초':' · 질의응답');
  s.insertAdjacentHTML('beforeend',`<footer>HAND BEAT · DIGITAL IMAGE PROCESSING · TEAM 03<span><i>${number(i+1)}</i> / ${slides.length}</span></footer><div class="progress" style="width:${100*(i+1)/slides.length}%"></div>`);
});
function scale() {
  document.documentElement.style.setProperty('--scale',Math.min(innerWidth/1920,innerHeight/1080));
}
// The diagram stays fully visible in print and with reduced motion enabled.
const architecture = $('.architecture');
const motion = matchMedia('(prefers-reduced-motion: no-preference)');
const cues = [
  [0, '게임을 실행하면 웹캠과 Pygame 창이 열립니다.'],
  [2.4, 'OpenCV가 영상을 전처리하고 MediaPipe가 손 관절을 찾습니다.'],
  [5.9, '곡과 난이도를 고르면 채보를 생성하거나 저장된 채보를 불러옵니다.'],
  [9.6, '3초 카운트다운 후 음악이 시작되면 손을 내리치는 순간을 감지합니다.'],
  [12.8, '게임은 손을 내리친 레인과 곡 시각을 채보의 노트와 비교합니다.'],
  [15.7, 'OpenCV가 웹캠 영상에 노트와 점수를 합성하고 Pygame이 화면에 표시합니다.']
];
const stages = [...architecture.querySelectorAll('.flow-stage,.flow-link')];
const pauseFlow = $('#flow-pause');
const flowDuration = 20;
let flowFrame = 0, elapsed = 0, started = 0, cueIndex = -1;
function drawFlow() {
  const cue = cues.findLastIndex(([at])=>elapsed>=at);
  if(cue!==cueIndex){
    cueIndex = cue;
    $('.flow-count').textContent = number(cue+1)+' / '+number(cues.length);
    $('.flow-caption').textContent = cues[cue][1];
  }
  for(const node of stages){
    const age = elapsed-Number(node.dataset.at);
    const duration = Number(node.dataset.duration||0);
    node.classList.toggle('arrived',age>=duration);
    if(duration){
      const moving = age>=0 && age<duration;
      node.classList.toggle('moving',moving);
      node.style.setProperty('--remaining',Math.max(0,Math.min(1,1-age/duration)));
    }else{
      node.classList.toggle('active',age>=0 && age<1.7);
    }
  }
  $('.flow-progress i').style.transform = 'scaleX('+elapsed/flowDuration+')';
}
function tickFlow(now) {
  elapsed = Math.min(flowDuration,Math.max(0,(now-started)/1000));
  drawFlow();
  if(elapsed<flowDuration) flowFrame = requestAnimationFrame(tickFlow);
  else {
    flowFrame = 0;
    pauseFlow.hidden = true;
  }
}
function startFlow() {
  cancelAnimationFrame(flowFrame);
  flowFrame = 0;
  elapsed = 0;
  if(!architecture.classList.contains('current') || !motion.matches) return;
  pauseFlow.hidden = false;
  pauseFlow.textContent = '일시정지';
  started = performance.now();
  tickFlow(started);
}
pauseFlow.onclick = () => {
  if(flowFrame){
    cancelAnimationFrame(flowFrame);
    flowFrame = 0;
    pauseFlow.textContent = '계속 재생';
  }else{
    started = performance.now()-elapsed*1000;
    flowFrame = requestAnimationFrame(tickFlow);
    pauseFlow.textContent = '일시정지';
  }
};
// Each photo sequence plays once. Choosing a frame holds it for discussion.
const photoSequences = [...document.querySelectorAll('.frame-sequence')].map(panel=>{
  const steps = [...panel.querySelectorAll('[data-caption]')];
  const view = panel.querySelector('.frame-view');
  const caption = panel.querySelector('figcaption');
  let timer;
  function selectFrame(i, autoplay=false) {
    clearTimeout(timer);
    steps.forEach((step,j)=>step.setAttribute('aria-pressed',String(i===j)));
    const photo = steps[i].querySelector('img').cloneNode();
    caption.textContent = photo.alt = steps[i].dataset.caption;
    view.querySelector('img').replaceWith(photo);
    if(autoplay && i<steps.length-1) timer = setTimeout(()=>selectFrame(i+1,true),3200);
  }
  steps.forEach((step,i)=>step.onclick = ()=>selectFrame(i));
  return (play)=>{
    clearTimeout(timer);
    const active = panel.closest('section').classList.contains('current');
    if(active || !play) selectFrame(play ? 0 : steps.length-1, play);
  };
});
function startPhotos() {
  photoSequences.forEach(start=>start(motion.matches));
}
motion.addEventListener('change',startPhotos);
window.addEventListener('beforeprint',()=>photoSequences.forEach(start=>start(false)));
window.addEventListener('afterprint',startPhotos);
$('#flow-replay').onclick = startFlow;
motion.addEventListener('change',startFlow);
function show(i) {
  const target = Math.max(0,Math.min(slides.length-1,i));
  if (target !== index) slides[index].querySelector('video')?.pause();
  index = target;
  slides.forEach((s,j)=>s.classList.toggle('current',index===j));
  startFlow();
  startPhotos();
  updateTitleStage();
  $('#prev').disabled = index===0;
  $('#next').disabled = index===slides.length-1;
  $('#announcement').textContent = slides[index].getAttribute('aria-label');
  const hash = '#'+slides[index].id;
  if (location.hash!==hash) history.replaceState(null,'',hash);
  window.scrollTo(0,0);
}
function readHash() {
  const n = /^#slide-(\d+)$/.exec(location.hash);
  show(n ? Number(n[1])-1 : 0);
}
function toggleNotes() {
  const visible = document.body.classList.toggle('show-notes');
  $('#notes').setAttribute('aria-pressed',String(visible));
}
async function toggleFull() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    $('#full').textContent = 'F11 사용';
  }
}
document.addEventListener('fullscreenchange',()=>{
  $('#full').textContent = document.fullscreenElement?'화면 복귀':'전체 화면';
  scale();
});
$('#prev').onclick=()=>show(index-1);
$('#next').onclick=()=>show(index+1);
$('#notes').onclick=toggleNotes;
$('#full').onclick=toggleFull;
document.querySelectorAll('button').forEach(button=>button.addEventListener('click',e=>{
  if(e.detail) button.blur();
}));
window.addEventListener('keydown',e=>{
  if(e.altKey||e.metaKey||e.ctrlKey) return;
  if(e.target.closest('video') && [' ','ArrowRight','ArrowLeft'].includes(e.key)) return;
  if(e.key===' ' && e.target.closest('button')) return;
  switch(e.key.toLowerCase()) {
    case 'arrowright':case 'pagedown':case ' ':show(index+1);break;
    case 'arrowleft':case 'pageup':show(index-1);break;
    case 'home':show(0);break;
    case 'end':show(slides.length-1);break;
    case 'q':show(slides.length-1);break;
    case 'r':
      if(!e.repeat && slides[index]===architecture) startFlow();
      if(!e.repeat && slides[index].querySelector('.frame-sequence')) startPhotos();
      break;
    case 'f':if(!e.repeat) toggleFull();break;
    case 'n':if(!e.repeat) toggleNotes();break;
    case 'escape':if(document.body.classList.contains('show-notes')) toggleNotes();return;
    default:return;
  }
  e.preventDefault();
});
window.addEventListener('resize',scale);
window.addEventListener('hashchange',readHash);
scale();
readHash();
