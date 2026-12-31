// Native focus scrolling misses sticky terrain and layout changes that retain
// focus. Recheck after layout, and leave pointer/touch interaction alone.
export function keepMeiliFocusVisible() {
  requestAnimationFrame(() => {
    const control = document.activeElement;
    if (!control?.closest('.workbench') || !control.matches(':focus-visible')) return;
    const box = control.getBoundingClientRect();
    const terrain = document.querySelector('.mountain-column');
    const terrainBox = terrain?.getBoundingClientRect();
    const sticky = terrain && getComputedStyle(terrain).position === 'sticky' &&
      box.right > terrainBox.left && box.left < terrainBox.right;
    const top = sticky ? Math.max(8, terrainBox.bottom + 8) : 8;
    if (box.top < top) window.scrollBy(0, box.top - top);
    else if (box.bottom > innerHeight - 8) window.scrollBy(0, box.bottom - innerHeight + 8);
  });
}
