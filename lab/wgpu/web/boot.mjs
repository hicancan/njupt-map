const flags = new URLSearchParams(location.search);
if (['bench','proof','smoke'].some(key => flags.has(key))) await import('./benchmark.mjs');
else await import('./app.js');
