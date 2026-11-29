// Mostra preços, total e troco enquanto a compra é preenchida.
// É só uma prévia: o servidor recalcula tudo ao registrar.
const precos = JSON.parse(document.getElementById('precos').textContent);
const form = document.getElementById('form-compra');
const itens = document.getElementById('itens');
const modelo = document.getElementById('item-vazio');
const totalLinhas = form.querySelector('[name$="-TOTAL_FORMS"]');
const maximoLinhas = Number(form.querySelector('[name$="-MAX_NUM_FORMS"]').value);
const botaoAdicionar = document.getElementById('adicionar-item');
const pagamento = form.elements.pagamento;
const recebido = form.elements.valor_recebido;

// Contas em centavos para não acumular erro de ponto flutuante
const emCentavos = (valor) => Math.round(Number(valor) * 100);
const reais = (centavos) => (centavos / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

function atualizar() {
    let total = 0;
    const pedidas = {};

    for (const linha of itens.querySelectorAll('.item-compra')) {
        const id = linha.querySelector('select').value;
        const quantidade = Math.max(0, Math.trunc(Number(linha.querySelector('input[type="number"]').value)));
        const resumo = linha.querySelector('.item-resumo');
        const produto = precos[id];
        let texto = '';
        let falta = false;

        if (produto) {
            const preco = emCentavos(produto.valor);
            total += preco * quantidade;
            // O mesmo produto em duas linhas divide o mesmo estoque
            pedidas[id] = (pedidas[id] || 0) + quantidade;
            falta = pedidas[id] > produto.estoque;
            texto = `Preço: ${reais(preco)} · Subtotal: ${reais(preco * quantidade)} · Estoque: ${produto.estoque}`;
            if (falta) texto += ' (insuficiente)';
        }
        resumo.textContent = texto;
        resumo.classList.toggle('aviso-estoque', falta);
    }

    document.getElementById('total').textContent = reais(total);

    const emDinheiro = pagamento.value === 'dinheiro';
    recebido.closest('.form-group').hidden = !emDinheiro;
    let troco = '';
    if (emDinheiro && recebido.value !== '') {
        const diferenca = emCentavos(recebido.value) - total;
        troco = diferenca >= 0 ? `Troco: ${reais(diferenca)}` : `Faltam ${reais(-diferenca)}`;
    }
    document.getElementById('troco').textContent = troco;

    botaoAdicionar.disabled = Number(totalLinhas.value) >= maximoLinhas;
}

botaoAdicionar.addEventListener('click', () => {
    const indice = Number(totalLinhas.value);
    itens.insertAdjacentHTML('beforeend', modelo.innerHTML.replaceAll('__prefix__', indice));
    totalLinhas.value = indice + 1;
    itens.lastElementChild.querySelector('select').focus();
    atualizar();
});

// A numeração não é refeita: o servidor ignora a linha que não chegar
itens.addEventListener('click', (evento) => {
    if (evento.target.matches('.remover-item')) {
        evento.target.closest('.item-compra').remove();
        botaoAdicionar.focus();
        atualizar();
    }
});

form.addEventListener('input', atualizar);
form.addEventListener('change', atualizar);
atualizar();
