const fs = require('node:fs');
const path = require('node:path');

fs.mkdirSync('public/vendor', {recursive: true});
for (const pkg of ['react', 'react-dom']) {
  const file = pkg + '.production.min.js';
  fs.copyFileSync(path.join('node_modules', pkg, 'umd', file), path.join('public/vendor', file));
}
// React and ReactDOM ship the same MIT license.
fs.copyFileSync('node_modules/react/LICENSE', 'public/vendor/LICENSE');
