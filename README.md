# Gestão de Loja em Django

Aplicação acadêmica para a equipe de uma loja: produtos com imagem e categoria, busca, registro de compras com baixa de estoque e painel de vendas.

## Como rodar (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Acesse http://127.0.0.1:8000/ e entre com a conta criada.

## Dados de demonstração (opcional)

```powershell
.\.venv\Scripts\python.exe manage.py popular
```

Cria categorias, produtos com imagem e uma compra. Funciona apenas com `DEBUG=True`.

## Acesso

Todo o sistema é restrito a contas da equipe (`is_staff`). Não há cadastro público: novas contas são criadas com `createsuperuser` ou em `/admin/`, marcando **Membro da equipe**.

| Ação | Operador (`is_staff`) | Administrador (superusuário) |
|---|---|---|
| Abrir e fechar o caixa | Sim | Sim |
| Registrar compra, suprimento, sangria e cancelamento | Não | Sim |
| Produtos, categorias, compras, comprovantes, histórico e painel | Não | Sim |

O operador vê o caixa atual (valor inicial, dinheiro esperado e totais por forma de pagamento) e, ao fechar, o resultado da conferência.

## Segurança da conta

- **Tentativas de login:** após 5 erros, o usuário fica bloqueado por 15 minutos naquele computador, na loja e no `/admin/`. A contagem fica na memória e zera ao reiniciar o servidor.
- **Sessão:** termina ao fechar o navegador ou após 30 minutos sem uso. Um formulário parado por mais tempo que isso precisa ser preenchido de novo. Alguns navegadores restauram a sessão ao reabrir; em computador compartilhado, use **Sair**.
- **Senha:** cada conta troca a sua em **Trocar senha**, no menu.
- **Cópias no navegador:** as páginas protegidas não são guardadas em cache.

Antes de publicar na internet ainda é preciso desligar `DEBUG`, definir `SECRET_KEY` e `ALLOWED_HOSTS` e exigir HTTPS.

## Caixa

1. **Abrir:** informe o dinheiro de troco. Há um único caixa aberto por vez, e sem ele não se registra compra.
2. **Vender:** em dinheiro, informe o valor recebido para o sistema calcular o troco.
3. **Movimentar:** suprimento coloca dinheiro; sangria retira. Ambos exigem motivo.
4. **Cancelar:** devolve o estoque e mantém a compra no histórico. Compras de um caixa já fechado não podem ser canceladas.
5. **Fechar:** informe o dinheiro contado. O sistema compara com o esperado (inicial + vendas em dinheiro + suprimentos − sangrias).

## Vendas e consultas

- **Tela de venda:** use **Adicionar item** para incluir produtos. Preço, subtotal, total e troco aparecem durante o preenchimento (exige JavaScript).
- **Envio duplo:** reenviar o mesmo formulário não registra a compra de novo.
- **Consulta:** filtre as compras por período e forma de pagamento; são 10 por página.
- **Comprovante:** aberto ao registrar a compra e pela lista, pronto para imprimir.

O sistema apenas registra as vendas: não processa pagamentos nem emite nota fiscal. O comprovante não tem valor fiscal.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py test
```
