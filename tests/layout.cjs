// Generate a self-contained Safari geometry check using the actual HTML and CSS.
const fs=require('fs');
const page=fs.readFileSync('web/index.html','utf8')
  .replace(/<script[^>]*><\/script>/g,'')
  .replace(/<link.*?>/,'<style>'+fs.readFileSync('web/style.css','utf8')+'</style>');
fs.mkdirSync('.runtime',{recursive:true});
fs.writeFileSync('.runtime/layout.html',`<!doctype html><meta charset="utf-8"><title>SQL Optimizer Layout</title>
<div id="summary"></div><script>
const page=${JSON.stringify(page)};
for(const width of [320,375,430,768,1280]){
  const frame=document.createElement('iframe');
  frame.width=width;frame.height=700;
  frame.onload=()=>{
    const d=frame.contentDocument;
    for(const mode of ['workspace','comparison','lab']){
      for(const id of ['workspace','comparison','lab'])d.getElementById(id).hidden=id!==mode;
      d.getElementById('heading').textContent='SQL до / SQL после';
      d.getElementById('context').open=true;
      const actual=d.documentElement.scrollWidth;
      const line=document.createElement('p');
      line.textContent=width+' '+mode+' '+actual+' '+(actual<=width?'PASS':'FAIL');
      document.getElementById('summary').append(line);
    }
  };
  frame.srcdoc=page;document.body.append(frame);
}
</script>`);
