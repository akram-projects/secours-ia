const fs=require('node:fs');const path=require('node:path');
fs.mkdirSync('public/vendor',{recursive:true});
for(const [pkg,file] of [['react','react.production.min.js'],['react-dom','react-dom.production.min.js']]){
 fs.copyFileSync(path.join('node_modules',pkg,'umd',file),path.join('public/vendor',file));
 fs.copyFileSync(path.join('node_modules',pkg,'LICENSE'),path.join('public/vendor',pkg+'.LICENSE'));
}
