if (!navigator.language.toLowerCase().startsWith('th')) {
  document.documentElement.lang = 'en';
  const text = document.getElementById('text');
  text.prepend(text.querySelector('[lang=en]'));
}
