export function showMessage(message, type = "error") {
  const oldMessage = document.querySelector(".validation-message");

  if (oldMessage) {
    oldMessage.remove();
  }

  const div = document.createElement("div");

  div.className = `validation-message ${type}`;

  div.textContent = message;

  document.querySelector(".scanner-section .container").prepend(div);
}
