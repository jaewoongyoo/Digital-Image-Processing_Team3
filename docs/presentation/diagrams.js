// Diagrams use the same 1920 × 1080 canvas units as the slide layouts.
const cyan = '#28e7ff', green = '#48f59a', purple = '#be83ff', red = '#ff5776',
  yellow = '#ffd45a', white = '#f4f8ff', gray = '#aab8d0', line = '#344965';
function svg(w,h,label,body) {
  return `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${body}</svg>`;
}
function path(d,color=line,width=3,fill='none',attrs='') {
  return `<path d="${d}" stroke="${color}" stroke-width="${width}" fill="${fill}" stroke-linecap="round" stroke-linejoin="round" ${attrs}/>`;
}
function dot(x,y,r,fill,stroke='none',sw=2) {
  return `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
}
function rect(x,y,w,h,fill,stroke='none',r=0) {
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" stroke-width="2" rx="${r}"/>`;
}
function label(x,y,t,size=28,color=white,weight=600,anchor='middle') {
  return `<text x="${x}" y="${y}" text-anchor="${anchor}" font-weight="${weight}" font-size="${size}" fill="${color}">${t}</text>`;
}
function group(transform,body,opacity=1) {
  return `<g transform="${transform}" opacity="${opacity}">${body}</g>`;
}
function arrow(x,y,end,color=gray) {
  return path(`M${x} ${y}H${end}m-13 -10 13 10-13 10`,color,3);
}
const repeat = (n,draw) => Array.from({length:n},(_,i)=>draw(i)).join('');
const joints = [[161,360],[104,313],[64,261],[35,220],[9,198],
  [100,189],[88,120],[82,76],[78,32],[150,173],[149,93],[149,46],[151,3],
  [199,182],[209,111],[214,69],[218,31],[245,210],[264,162],[274,135],[283,104]];
const palm = 'M125 376 Q128 347 100 321 L23 226 Q-22 177 20 185 Q34 188 59 220 L84 234 L62 38 Q60 12 80 13 Q96 14 98 36 L121 158 L132 20 Q133 -17 154 -14 Q172 -12 170 21 L172 153 L200 31 Q207 5 225 12 Q242 18 234 48 L217 177 L267 99 Q278 77 294 88 Q310 96 297 121 L267 205 Q249 289 223 318 L212 376';
function skeleton(color,showSkin=true) {
  const bones = [[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]];
  return (showSkin ? path(palm,color+'90',2,color+'12') : '')+
    bones.map(b=>path('M'+b.map(i=>joints[i].join(' ')).join('L'),color,3)).join('')+
    joints.map(([x,y],i)=>dot(x,y,i===9?11:6,'#0b1428',i===9?green:white,3)).join('')+
    dot(150,173,21,'none',green,2);
}
function fist() {
  return path('M55 286Q16 237 41 141L57 70Q63 37 99 59Q139 16 171 50Q213 32 232 72Q278 72 270 132L257 231Q249 273 218 296L210 340H80L76 301Z',green,7,'#103638')+
    path('M100 57L92 119M171 50L165 128M232 72L220 160M50 151Q65 101 107 131L180 163Q214 193 163 217L99 198M224 156Q265 184 264 141',green,7);
}
function cover() {
  const field=repeat(5,i=>path(`M${310+i*78} 0L${40+215*i} 685`,line,2))+
    repeat(14,i=>path(`M20 ${70+i*44}H908`,line,1));
  const glow=(x,y,c)=>repeat(8,i=>dot(x,y,30+31*i,'none',c+'21',1.5));
  return svg(928,696,'4개 레인을 배경으로 양손 관절과 리듬을 표현한 삽화',
    group('',field,.45)+glow(273,335,cyan)+glow(660,265,purple)+
    group('translate(43 174) rotate(-12 200 200) scale(1.18)',skeleton(cyan))+
    group('translate(894 75) scale(-1 1) rotate(-14 200 200) scale(1.2)',skeleton(purple))+
    path('M15 506H115L133 479L157 527L182 506H277L303 470L330 559L358 506H410L455 403L499 575L534 486L554 506H655L692 443L733 540L761 506H910','#090f2080',15)+
    path('M15 506H115L133 479L157 527L182 506H277L303 470L330 559L358 506H410L455 403L499 575L534 486L554 506H655L692 443L733 540L761 506H910',white,4));
}
function action(kind) {
  const colors={tap:cyan,hold:green,chord:purple},color=colors[kind];
  const xs=kind==='chord'?[62,410]:[178];
  return svg(472,329,kind+' 손동작과 노트 설명도',
    repeat(5,i=>path(`M${i*116+4} 30V302`,line,1.5))+
    repeat(4,i=>rect(i*116+12,277,100,12,'#364766','none',5))+
    (kind==='chord'?path('M62 177H410',purple,8):'')+
    xs.map((x,i)=>group('translate('+x+' 0)',
      (kind==='hold'?rect(-12,112,24,102,yellow,'none',8):'')+
      rect(-47,kind==='chord'?161:205,94,31,color,white,7)+
      group('translate('+(i?53:-53)+' 11) scale('+(i?-.34:.34)+' .34)',kind==='hold'?fist():skeleton(color))+
      (kind==='tap'?path('M0 152V187m-12 -12 12 12 12 -12',cyan,5):''))).join(''));
}
function flow() {
  // Times are presentation cues in seconds, independent of the game's frame rate.
  function stage(x,y,w,title,detail,color,at) {
    return `<g class="flow-stage" data-at="${at}" style="color:${color}">`+
      rect(x,y,w,112,'#111d33',color,12)+
      label(x+w/2,y+47,title,30,color,700)+label(x+w/2,y+85,detail,23,white,400)+'</g>';
  }
  function link(d,color,at,duration,dir='right') {
    const tip = {right:'m-12 -9 12 9-12 9',up:'m-9 12 9-12 9 12',down:'m-9 -12 9 12 9 -12'}[dir];
    return `<g class="flow-link" data-at="${at}" data-duration="${duration}">`+
      path(d,line,3)+path(d,color,4,'none','class="signal" pathLength="1"')+
      path(d,color,9,'none','class="pulse" pathLength="1"')+
      path('M'+d.split('L').pop()+tip,color,4,'none','class="tip"')+'</g>';
  }
  return svg(1708,534,'게임 시작 후 웹캠과 음악을 준비합니다. 손동작과 채보, 곡 시각으로 판정한 결과를 웹캠 영상에 합성합니다.',
    stage(2,212,178,'게임 실행','main.py',white,0)+
    link('M180 268H211V131Q211 115 227 115L244 115',cyan,2.4,.85)+
    stage(256,59,224,'영상 전처리','OpenCV',cyan,3.25)+
    link('M480 115L542 115',cyan,4.1,.55)+
    stage(554,59,246,'손 관절 추적','MediaPipe Hands',cyan,4.65)+
    link('M800 115L862 115',cyan,9.6,.65)+
    stage(874,59,224,'동작 검출','레인 · 타격 순간',cyan,10.25)+
    link('M1098 115H1314Q1330 115 1330 131L1330 200',cyan,12.8,1.25,'down')+
    link('M180 268H211V405Q211 421 227 421L244 421',purple,5.9,.8)+
    stage(256,365,224,'곡 선택','음원 · 난이도',purple,6.7)+
    link('M480 421L542 421',purple,7.5,.5)+
    stage(554,365,246,'채보 준비','자동 생성 · JSON',purple,8)+
    link('M800 421L862 421',purple,9.6,.65)+
    stage(874,365,224,'음원 재생','AudioManager',purple,10.25)+
    link('M677 365V336Q677 320 693 320H1150Q1166 320 1166 304V303Q1166 291 1180 291L1208 291',purple,11.2,2.85)+
    label(920,307,'노트 목록',23,purple)+
    link('M1098 421H1314Q1330 421 1330 405L1330 336',purple,12.8,1.25,'up')+
    label(1211,406,'보정된 곡 시각',23,purple)+
    stage(1220,212,220,'게임 판정','GameManager',green,14.05)+
    link('M1440 268L1494 268',green,16.6,.65)+
    link('M368 59V49Q368 33 384 33H1590Q1606 33 1606 49L1606 200',cyan,15.7,1.55,'down')+
    label(987,20,'웹캠 영상',23,cyan)+
    link('M986 477V497Q986 513 1002 513H1590Q1606 513 1606 497L1606 336',purple,15.7,1.55,'up')+
    label(1330,499,'곡 시각',23,purple)+
    stage(1506,212,200,'화면 출력','OpenCV · Pygame',green,17.25)+
    label(492,251,'키보드 대체 입력',26,gray)+label(492,285,'D / F / J / K',23,gray,400)+
    path('M619 251H1208m-12 -9 12 9-12 9',gray,2,'none','stroke-dasharray="8 8"')+
    label(908,237,'웹캠 영상이 없을 때',23,gray,400));
}
function vision(){
  return svg(1708,438,'추론 영상을 축소하고 9번 관절의 좌표를 원래 네 개 레인에 복원하는 예시',
    label(184,427,'cv2.VideoCapture · cv2.flip',25,cyan)+
    label(568,427,'cv2.resize · cv2.cvtColor',25,cyan)+
    rect(2,17,364,273,'#111e33',line)+group('translate(95 46) scale(.59)',skeleton(gray))+
    label(184,342,'640 × 480',35)+label(184,385,'좌우 반전',25,gray)+arrow(390,151,444)+
    rect(477,83,182,136.5,'#111e33',cyan)+group('translate(525 96) scale(.30)',skeleton(cyan))+
    label(568,342,'320 × 240',35,cyan)+label(568,385,'축소와 BGR → RGB 변환',25,gray)+arrow(699,151,753)+
    group('translate(858 28) scale(.68)',skeleton(cyan,false))+
    label(960,342,'손별 관절 21개',34)+label(960,385,'MediaPipe Hands · 최대 두 손',25,gray)+arrow(1156,151,1215)+
    rect(1283,0,400,300,'#111e33',line)+rect(1383,0,100,300,'#133135')+
    repeat(4,i=>path(`M${1283+100*i} 0V300`,line,2)+label(1333+i*100,277,'0'+(i+1),25,i===1?green:gray))+
    dot(1433,150,18,'none',green,3)+dot(1433,150,7,green)+label(1522,117,'9번',24,green)+
    label(1483,342,'기준 좌표 복원',34,green)+label(1483,385,'레인 폭 160px',25,gray));
}
function handDiagram(){
  let figure=group('translate(165 85) scale(1.45)',skeleton(cyan));
  for(const [i,l,x,y] of [[0,'손목  0',690,645],[9,'중지 MCP  9',717,367],[5,'5  MCP',0,405],[6,'6  PIP',0,250],[8,'8  TIP',0,106]]) {
    const [a,b]=joints[i],px=a*1.45+165,py=b*1.45+85,color=i===9?green:white;
    figure+=path('M'+px+' '+py+'L'+(x?546:184)+' '+(y-9)+'H'+(x?x-151:112),color,2)+dot(px,py,9,color)+label(x,y,l,25,color,600,x?'end':'start');
  }
  return svg(740,690,'0은 손목, 9는 중지 뿌리, 검지의 5, 6, 8은 MCP, PIP, TIP',figure);
}
function hit() {
  const X=t=>100+6.3*t,Y=y=>110+(y-210)*10;
  const points=[[0,210],[40,218],[80,234],[120,244]];
  return svg(947,561,'가상 좌표로 계산한 하강 속도가 80ms 시점에 타격 기준을 충족',
    label(14,30,'손의 y좌표 (px) ↓',24,gray,500,'start')+label(925,30,'가상 좌표 예시',23,gray,400,'end')+
    points.map(([t,y],i)=>path(`M100 ${Y(y)}H908`,line,2)+label(74,Y(y)+8,y,24,gray,500,'end')+
      path(`M${X(t)} 85V488`,i===2?cyan:line,1,'none','stroke-dasharray="6 8"')+
      label(X(t),528,t+'ms',25,i===2?cyan:gray)).join('')+
    path('M100 110L352 190L604 350',cyan,6)+path('M604 350L856 450',gray,4,'none','stroke-dasharray="9 9"')+
    points.map(([t,y],i)=>dot(X(t),Y(y),i===2?14:9,i===3?gray:cyan)).join('')+
    dot(604,350,28,'none',cyan,3)+label(646,316,'HIT',44,cyan,800,'start')+label(896,377,'추가 타격 억제',25,gray,600,'end'));
}
function timeline(){
  return svg(1708,306,'왼손은 6초부터 8초까지 유지, 오른손은 7초에 타격, 8.5초에 동시타격',
    [6,6.5,7,7.5,8,8.5,9].map((n,i)=>label(292+i*227,31,n+'초',25,gray)+
      path(`M${292+i*227} 60V269`,line,2,'none','stroke-dasharray="5 6"')).join('')+
    [115,230].map((y,i)=>label(0,y+10,i?'오른손   03':'왼손   02',31,white,650,'start')+path('M230 '+y+'H1690',line)).join('')+
    rect(292,97,908,36,'#153633',green,7)+rect(292,90,38,50,green,'none',5)+
    path('M344 115H1184',yellow,7)+label(710,91,'HOLD',26,green,700)+
    rect(701,208,90,44,cyan,'none',7)+label(746,191,'TAP',26,cyan)+
    path('M1427 115V230',purple,8)+rect(1382,93,90,44,purple,'none',7)+rect(1382,208,90,44,purple,'none',7)+
    label(1461,182,'CHORD',27,purple,700,'start'));
}
// Absolute sample peaks in 150 equal intervals of the bundled Neon Action II recording.
const peaks=[71, 60, 57, 62, 61, 70, 61, 65, 94, 98, 93, 92, 88, 94, 91, 89, 96, 89, 88, 94, 94, 90, 94, 92, 91, 93, 93, 94, 94, 94, 94, 91, 92, 92, 91, 91, 93, 95, 91, 92, 94, 92, 94, 91, 94, 95, 98, 89, 95, 92, 94, 93, 92, 92, 94, 90, 88, 90, 92, 95, 93, 95, 97, 93, 96, 91, 95, 98, 92, 92, 97, 92, 98, 95, 84, 87, 90, 94, 89, 89, 92, 88, 93, 95, 92, 90, 96, 93, 93, 93, 94, 94, 87, 91, 89, 93, 94, 92, 91, 92, 89, 93, 94, 94, 92, 92, 93, 93, 88, 94, 90, 94, 89, 94, 91, 96, 91, 92, 90, 89, 94, 90, 93, 92, 92, 95, 92, 97, 85, 91, 94, 95, 92, 89, 93, 94, 91, 94, 92, 97, 50, 33, 22, 14, 5, 2, 0, 0, 0, 0];
function wave() {
  return svg(805,110,'Neon Action II의 구간별 최대 진폭',peaks.map((v,i)=>path(`M${i*5.35} ${55-v/2}v${v||1}`,i<40?purple:cyan,3)).join(''));
}
function projection() {
  const x=(i,d)=>400+(i-2)*179*(.4+.6*d),y=d=>66+485*d;
  return svg(929,675,'같은 시간 간격의 네 위치를 보여 주는 노트 원근 투영 설명도',
    label(400,15,'같은 시간 간격으로 본 노트 위치',24,gray)+
    repeat(5,i=>path(`M${x(i,0)} 66 L${x(i,1)} 551`,line,3))+
    repeat(4,i=>{const p=i/3,d=.45*p+.55*p*p,s=.4+.6*d;
      return path(`M${x(0,d)} ${y(d)}H${x(4,d)}`,line,1.5)+
        rect(x(1.5,d)-69*s,y(d)-22*s,138*s,44*s,cyan,'none',6)+
        path(`M${x(4,d)+12} ${y(d)}H785`,line,2,'none','stroke-dasharray="4 6"')+
        label(805,y(d)+8,['1.95초 전','1.30초 전','0.65초 전','도착'][i],26,white,500,'start');
    })+
    repeat(4,i=>rect(x(i+.5,1)-78,519,156,64,i===1?'#28e7ff38':'#111a2d77',i===1?cyan:line,10)+label(x(i+.5,1),630,'0'+(i+1),25,gray))+
    label(x(1.5,1),496,'PERFECT',31,white,800));
}
function gap(){
  return svg(850,312,'23.190초와 23.367초의 간격은 177ms로 웹캠의 같은 레인 재입력 간격 200ms보다 23ms 짧음',
    rect(65,110,720,48,'#153342')+rect(702,110,83,48,'#492334')+
    path('M65 88V172M702 88V172',cyan,4)+path('M785 88V193',red,4)+
    label(65,62,'23.190초',25,gray)+label(702,62,'23.367초',25,gray)+
    label(385,146,'노트 간격 177ms',32,cyan,750)+
    path('M65 198V211H785V198',gray,2)+label(425,263,'웹캠 재입력 제한 200ms',30));
}
const artwork={cover,tap:()=>action('tap'),hold:()=>action('hold'),chord:()=>action('chord'),
  flow,vision,joints:handDiagram,hit,timeline,wave,projection,gap};
document.querySelectorAll('[data-art]').forEach(el=>{el.innerHTML=artwork[el.dataset.art]();});
document.querySelectorAll('[data-bars]').forEach(chart=>{
  const values=chart.dataset.bars.split(',').map(Number);
  chart.innerHTML=values.map((n,i)=>{
    const parts=n===428?[392,18,18]:[n];
    const bars=parts.map(v=>`<i style="width:${100*v/Math.max(...values)}%"></i>`).join('');
    return `<div class="bar">${['EASY','NORMAL','HARD'][i]}<div class="track">${bars}</div><strong>${n.toLocaleString('en-US')}</strong></div>`;
  }).join('');
});
