import React from 'react';
import { createRoot } from 'react-dom/client';

function App() {
  return (
    <main>
      <h1>YATRIQ</h1>
      <p>Railway delay intelligence research prototype</p>
      <p>Data feasibility and verified observations are not yet configured.</p>
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
