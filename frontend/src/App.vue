<template>
  <main class="shell">
    <section class="panel">
      <p class="eyebrow">Ralph</p>
      <h1>Claude loop dashboard</h1>
      <p class="summary">Shared files and local storage are ready.</p>
    </section>
  </main>
</template>

<style scoped>
.shell {
  min-height: 100vh;
  display: grid;
  place-items: center;
  margin: 0;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #172026;
  background: #f6f7f4;
}

.panel {
  width: min(560px, calc(100vw - 32px));
  border: 1px solid #d7ddd2;
  border-radius: 8px;
  padding: 32px;
  background: #ffffff;
}

.eyebrow {
  margin: 0 0 8px;
  font-size: 0.82rem;
  font-weight: 700;
  text-transform: uppercase;
  color: #396b53;
}

h1 {
  margin: 0;
  font-size: 2rem;
  line-height: 1.15;
}

.summary {
  margin: 12px 0 0;
  color: #4c5961;
}
</style>
