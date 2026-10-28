// Botão "Mostrar / Ocultar" dentro de cada campo de senha da página.
// Arquivo único para login, cadastro, redefinição e troca de senha.
document.querySelectorAll('input[type="password"]').forEach(campo => {
  if (campo.parentNode.classList.contains('campo-senha')) return;
  const caixa = document.createElement('div');
  caixa.className = 'campo-senha';
  campo.parentNode.insertBefore(caixa, campo);
  caixa.appendChild(campo);

  const botao = document.createElement('button');
  botao.type = 'button';
  botao.className = 'ver-senha';
  botao.textContent = 'Mostrar';
  botao.setAttribute('aria-label', 'Mostrar senha');
  botao.onclick = () => {
    const mostrar = campo.type === 'password';
    campo.type = mostrar ? 'text' : 'password';
    botao.textContent = mostrar ? 'Ocultar' : 'Mostrar';
    botao.setAttribute('aria-label', mostrar ? 'Ocultar senha' : 'Mostrar senha');
  };
  caixa.appendChild(botao);
});
