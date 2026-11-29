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
