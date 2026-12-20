export const palettes=[
  {id:'citrus',name:'Citrus Night',a:'#D4FF5A',b:'#F2793A',c:'#FBE78A',d:'#93B4FB',e:'#9C8CF7',f:'#1C2E1F',pop:'#1F9D55',glow:'#CBFF4D'},
  {id:'cobalt',name:'Cobalt',a:'#0A64F5',b:'#6FA2FF',c:'#C9DAFA',d:'#A9C4FF',e:'#3D3DF5',f:'#0B1B3F',pop:'#0A64F5',glow:'#6FA2FF'},
  {id:'forest',name:'Forest',a:'#CBFF4D',b:'#1F9D55',c:'#F3EEDC',d:'#BDEBCB',e:'#3A5A3F',f:'#14241A',pop:'#1F9D55',glow:'#CBFF4D'},
  {id:'sorbet',name:'Sorbet',a:'#FF7A6B',b:'#FFC2D1',c:'#FFF07A',d:'#A8F0D1',e:'#C9B6FF',f:'#2B1E3A',pop:'#FF7A6B',glow:'#FFC2D1'},
  {id:'ember',name:'Mono Ember',a:'#FF5A1F',b:'#E9DFCF',c:'#D9CBB4',d:'#A3A39E',e:'#3A3A3A',f:'#141414',pop:'#FF5A1F',glow:'#FF5A1F'}
];

const modes={
  light:{g1:'#D5D8DF',g2:'#BCC0CA',n:'#FFFFFF',k:'#161616',fg:'#121212',fgm:'#5D6168',chrome:'#FFFFFF'},
  dark:{g1:'#0B0B0C',g2:'#000000',n:'#1A1A1A',k:'#242424',fg:'#F4F4F2',fgm:'#8C8C88',chrome:'#1A1A1A'}
};

function luminance(hex) {
  const values=hex.match(/[0-9a-f]{2}/gi).map(value=>parseInt(value,16)/255)
    .map(value=>value<=0.03928?value/12.92:((value+0.055)/1.055)**2.4);
  return 0.2126*values[0]+0.7152*values[1]+0.0722*values[2];
}

export function readBentoTheme() {
  try {
    const palette=localStorage.getItem('bento:palette');
    const mode=localStorage.getItem('bento:mode');
    return {
      palette:palettes.some(item=>item.id===palette)?palette:'citrus',
      mode:mode==='dark'?'dark':'light'
    };
  } catch {
    return {palette:'citrus',mode:'light'};
  }
}

export function applyBentoTheme(theme) {
  const root=document.documentElement;
  const palette=palettes.find(item=>item.id===theme.palette)||palettes[0];
  const mode=modes[theme.mode]||modes.light;
  root.dataset.theme=theme.mode;
  root.dataset.mode=theme.mode;
  root.style.colorScheme=theme.mode;
  for(const [key,value] of Object.entries({...palette,...mode}))root.style.setProperty(`--${key}`,value);
  for(const slot of 'abcdefnk') {
    const value=slot==='n'?mode.n:slot==='k'?mode.k:palette[slot];
    root.style.setProperty(`--${slot}-ink`,luminance(value)>0.32?'#141414':'#F7F7F5');
  }
}

export function persistBentoTheme(theme) {
  try {
    localStorage.setItem('bento:palette',theme.palette);
    localStorage.setItem('bento:mode',theme.mode);
  } catch {}
}
