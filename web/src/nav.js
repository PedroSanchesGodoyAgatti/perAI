export function navegar(caminho) {
  history.pushState(null, "", caminho);
  dispatchEvent(new PopStateEvent("popstate"));
  scrollTo(0, 0);
}
