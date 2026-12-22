(() => {
  const help = document.getElementById("help");
  const input = document.getElementById("helpSearch");
  const count = document.getElementById("helpCount");
  const list = document.getElementById("topics");
  const normalize = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const topics = Array.from(list.querySelectorAll("details"), element => ({
    element, text: normalize(element.textContent)
  }));

  function filter() {
    const query = normalize(input.value.trim());
    const words = query.split(/\s+/);
    let matches = 0;
    for (const {element, text} of topics) {
      element.hidden = !words.every(word => text.includes(word));
      element.open = !element.hidden && (query !== "" || element === topics[0].element);
      if (!element.hidden) matches++;
    }
    count.textContent = matches === 0 ? "Nenhum tópico encontrado. Tente outra palavra." :
      matches === 1 ? "1 tópico" : matches + " tópicos";
    list.scrollTop = 0;
  }

  input.oninput = filter;
  help.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      help.close();
    }
  });
  document.getElementById("helpButton").onclick = () => {
    input.value = "";
    filter();
    help.showModal();
    input.focus();
  };
})();
