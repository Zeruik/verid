// This short arithmetic illustration uses only the twelve values printed in the page.
// The Verid application runs its own fixed analysis separately.
'use strict';

const omit = document.querySelector('#omit');
const rows = Array.from(document.querySelectorAll('.reading'));
function compare() {
  const groups = {control: [], treatment: []};
  for (const row of rows) {
    const skipped = row.dataset.sample === omit.value;
    row.classList.toggle('omitted', skipped);
    if (!skipped) groups[row.dataset.group].push(Number(row.dataset.value));
  }
  const mean = a => a.reduce((total, value) => total + value, 0) / a.length;
  const control = mean(groups.control);
  const treatment = mean(groups.treatment);
  // Each group has either five or six integer readings in this fixed example.
  const difference = Math.round((treatment - control) * 10) / 10;
  for (const [group, value] of Object.entries({control, treatment})) {
    const label = document.getElementById(group);
    label.textContent = value;
    label.classList.toggle('fraction', !Number.isInteger(value));
    label.setAttribute('y', (group === 'control' ? 101 : 265) + (Number.isInteger(value) ? 13 : 10));
  }
  document.querySelector('#difference').textContent = difference;
  document.querySelector('#equation').textContent = treatment + ' − ' + control + ' = ' + difference;
}
omit.addEventListener('change', compare);
compare();
document.querySelector('.experiment').hidden = false;

const platforms = document.querySelectorAll('[data-platform]');
function displayPlatform(choice) {
  for (const button of platforms) {
    button.setAttribute('aria-pressed', String(button.dataset.platform === choice));
  }
  for (const element of document.querySelectorAll('[data-system]')) {
    element.hidden = element.dataset.system !== choice;
  }
}
for (const button of platforms) {
  button.addEventListener('click', () => displayPlatform(button.dataset.platform));
}
displayPlatform('win');
document.querySelector('.platforms').hidden = false;
for (const label of document.querySelectorAll('.platform-label')) label.hidden = true;

const notice = document.querySelector('#copy-notice');
for (const button of document.querySelectorAll('.copy')) {
  const initial = button.textContent;
  const code = button.parentNode.querySelector('code');
  button.hidden = false;
  let timer;
  button.addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = button.dataset.done;
      notice.textContent = button.dataset.done;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.parentNode.querySelector('.platform-label').hidden = false;
      button.parentNode.querySelector('.platform-label').textContent = button.dataset.select;
      notice.textContent = button.dataset.select;
    }
    timer = setTimeout(() => {
      button.textContent = initial;
      button.parentNode.querySelector('.platform-label').hidden = true;
      notice.textContent = '';
    }, 3600);
  });
}
