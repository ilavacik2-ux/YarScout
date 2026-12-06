let activeConcept = 1;
const names = {
  1: "01 · Aero Blade Wings 3D",
  2: "02 · Stealth Shield Wings 3D",
  3: "03 · Apex Titanium Monogram 3D",
  4: "04 · Hypercar Ruby Jewel 3D"
};

function selectConcept(id) {
  activeConcept = id;
  document.querySelectorAll('.concept-card').forEach((c, idx) => {
    if (idx + 1 === id) {
      c.classList.add('selected');
      c.querySelector('.select-btn').innerText = 'ВЫБРАН';
    } else {
      c.classList.remove('selected');
      c.querySelector('.select-btn').innerText = 'ВЫБРАТЬ';
    }
  });
  document.getElementById('selectedTitle').innerText = names[id];
  if (window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.HapticFeedback) {
    window.Telegram.WebApp.HapticFeedback.impactOccurred('medium');
  }
}

function applyChoice() {
  // Сохраняем в localStorage и перенаправляем на главную
  localStorage.setItem('yarscout_preferred_logo', activeConcept);
  alert('Выбран концепт ' + activeConcept + '! Сейчас обновим заставку и сайт.');
  window.location.href = '/index.html?logo=' + activeConcept;
}

document.querySelectorAll(".concept-card").forEach((card, index) => {
  card.addEventListener("click", () => selectConcept(index + 1));
});
document.getElementById("applyChoice").addEventListener("click", applyChoice);
