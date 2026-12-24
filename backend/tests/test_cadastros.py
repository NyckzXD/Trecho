"""Cadastro de motoristas e placas e atribuição manual às viagens."""

from app.exemplos import MOTORISTAS
from tests.test_analisador import _cte, _cte_obs, _enviar, _mdfe, cli  # noqa: F401  (cli é fixture)
from tests.test_dados_por_usuario import _cliente

CPF_NOVO = "52998224725"  # CPF válido que não está nos exemplos


def _motorista(cli, nome="CARLOS DE TESTE", cpf=CPF_NOVO, **extra):
    r = cli.post("/api/motoristas", json={"nome": nome, "cpf": cpf, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _veiculo(cli, placa="XYZ9A87", **extra):
    r = cli.post("/api/veiculos", json={"placa": placa, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _limpar_cadastros(cli):
    for m in cli.get("/api/motoristas").json():
        cli.delete(f"/api/motoristas/{m['id']}")
    for v in cli.get("/api/veiculos").json():
        cli.delete(f"/api/veiculos/{v['id']}")


def _viagem_mdfe(cli):
    ch1, x1 = _cte(1, "1000.00")
    ch2, x2 = _cte(2, "500.00")
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "m.xml": _mdfe(1, "ABC1D23", 0, [ch1, ch2])[1]})
    return cli.get("/api/viagens").json()["itens"][0]["ref"]


def test_validacoes_do_cadastro(cli):
    _limpar_cadastros(cli)
    assert cli.post("/api/motoristas", json={"nome": "  ", "cpf": None}).status_code == 400
    assert cli.post("/api/motoristas", json={"nome": "Fulano", "cpf": "123.456.789-00"}).status_code == 400
    m = _motorista(cli, nome="  Carlos   de Teste ", cpf="529.982.247-25")
    assert (m["nome"], m["cpf"]) == ("Carlos de Teste", CPF_NOVO)
    assert cli.post("/api/motoristas", json={"nome": "Outro", "cpf": CPF_NOVO}).status_code == 409
    _motorista(cli, nome="Sem Documento", cpf=None)
    assert cli.post("/api/motoristas", json={"nome": "sem documento"}).status_code == 409  # mesmo nome, sem CPF

    v = _veiculo(cli, placa="xyz-9a87", descricao="Scania R450")
    assert (v["placa"], v["tipo"]) == ("XYZ9A87", "tracao")
    assert cli.post("/api/veiculos", json={"placa": "XYZ9A87"}).status_code == 409
    assert cli.post("/api/veiculos", json={"placa": "12345"}).status_code == 400
    assert cli.post("/api/veiculos", json={"placa": "ABC1234", "tipo": "moto"}).status_code == 400
    r = cli.put(f"/api/veiculos/{v['id']}", json={"placa": "XYZ9A87", "tipo": "reboque", "ativo": False})
    assert r.json()["tipo"] == "reboque" and r.json()["ativo"] is False


def test_atribuicao_manual_vale_mais_que_o_mdfe(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    mot, vei = _motorista(cli), _veiculo(cli)
    r = cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": vei["id"], "motorista_id": mot["id"], "observacao": "troca de cavalo"})
    assert r.status_code == 200, r.text
    assert r.json()["veiculo"]["placa"] == "XYZ9A87" and r.json()["observacao"] == "troca de cavalo"

    v = cli.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["placa_xml"], v["motorista_nome"], v["atribuicao_manual"]) == ("XYZ9A87", "ABC1D23", "CARLOS DE TESTE", True)
    assert v["xml"] == {"placa": "ABC1D23", "reboques": ["REB0X00"], "motorista_nome": MOTORISTAS[0][0], "motorista_cpf": MOTORISTAS[0][1]}
    assert {c["placa"] for c in v["lista_ctes"]} == {"XYZ9A87"}
    assert {c["origem_veiculo"] for c in v["lista_ctes"]} == {"manual"}

    placas = {l["chave"]: l["faturamento"] for l in cli.get("/api/agrupado/placa").json()}
    assert placas == {"XYZ9A87": 1500}
    assert [l["chave"] for l in cli.get("/api/agrupado/motorista").json()] == [CPF_NOVO]
    assert cli.get("/api/resumo").json()["atribuido_manual"] == {"ctes": 2, "faturamento": 1500}
    assert "XYZ9A87" in cli.get("/api/opcoes").json()["placas"]
    assert cli.get("/api/viagens", params={"placa": "XYZ9A87"}).json()["total"] == 1
    assert cli.get("/api/viagens", params={"placa": "ABC1D23"}).json()["total"] == 0
    assert cli.get("/api/viagens", params={"busca": "ABC1D23"}).json()["total"] == 1  # a busca acha pela placa do XML

    # em uso: não exclui, só desativa
    assert cli.delete(f"/api/motoristas/{mot['id']}").status_code == 409
    assert cli.delete(f"/api/veiculos/{vei['id']}").status_code == 409
    assert next(m for m in cli.get("/api/motoristas").json() if m["id"] == mot["id"])["viagens"] == 1

    # editar o cadastro muda a viagem
    cli.put(f"/api/motoristas/{mot['id']}", json={"nome": "CARLOS RENOMEADO", "cpf": CPF_NOVO})
    assert cli.get(f"/api/viagens/{ref}").json()["motorista_nome"] == "CARLOS RENOMEADO"

    # só o motorista: a placa volta a ser a do MDF-e
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"motorista_id": mot["id"]})
    v = cli.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["motorista_nome"], v["atribuicao_manual"]) == ("ABC1D23", "CARLOS RENOMEADO", True)

    # remover: tudo volta ao XML
    assert cli.delete(f"/api/viagens/{ref}/atribuicao").status_code == 200
    v = cli.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["motorista_nome"], v["atribuicao"], v["atribuicao_manual"]) == ("ABC1D23", MOTORISTAS[0][0], None, False)
    assert {c["origem_veiculo"] for c in v["lista_ctes"]} == {"mdfe"}
    assert cli.delete(f"/api/motoristas/{mot['id']}").status_code == 200


def test_atribuicao_sobrevive_a_excluir_e_importar_de_novo(cli):
    _limpar_cadastros(cli)
    ch1, x1 = _cte(1, "1000.00")
    chm, xm = _mdfe(1, "ABC1D23", 0, [ch1])
    _enviar(cli, {"1.xml": x1, "m.xml": xm})
    ref = cli.get("/api/viagens").json()["itens"][0]["ref"]
    vei = _veiculo(cli)
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": vei["id"]})

    imp = cli.get("/api/importacoes").json()[0]["id"]
    assert cli.delete(f"/api/importacoes/{imp}").status_code == 200
    _enviar(cli, {"1.xml": x1, "m.xml": xm})
    novo = cli.get("/api/viagens").json()["itens"][0]
    # o MDF-e foi apagado e criado de novo (o id pode mudar); a atribuição foi guardada pela chave
    assert (novo["placa"], novo["atribuicao_manual"]) == ("XYZ9A87", True)

    # reimportar o mesmo arquivo também não apaga
    _enviar(cli, {"1.xml": x1, "m.xml": xm})
    assert cli.get("/api/viagens").json()["itens"][0]["placa"] == "XYZ9A87"


def test_atribuicao_em_romaneio(cli):
    _limpar_cadastros(cli)
    rom = {"Romaneio": "4242"}
    _enviar(cli, {"1.xml": _cte_obs(1, obs_cont=rom, valor="100.00")[1], "2.xml": _cte_obs(2, obs_cont=rom, valor="50.00")[1]})
    mot, vei = _motorista(cli, cpf=None, nome="ZE DO ROMANEIO"), _veiculo(cli)
    assert cli.put("/api/viagens/R4242/atribuicao", json={"veiculo_id": vei["id"], "motorista_id": mot["id"]}).status_code == 200
    v = cli.get("/api/viagens/R4242").json()
    assert (v["placa"], v["motorista_nome"], v["atribuicao_manual"]) == ("XYZ9A87", "ZE DO ROMANEIO", True)
    assert v["atribuicao"]["motorista"]["nome"] == "ZE DO ROMANEIO"
    assert {l["chave"] for l in cli.get("/api/agrupado/placa").json()} == {"XYZ9A87"}
    assert cli.put("/api/viagens/R0000/atribuicao", json={"veiculo_id": vei["id"]}).status_code == 404
    assert cli.put("/api/viagens/M999999/atribuicao", json={"veiculo_id": vei["id"]}).status_code == 404
    assert cli.put("/api/viagens/R4242/atribuicao", json={}).status_code == 400


def test_nao_atribui_cadastro_desativado(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    vei = _veiculo(cli, ativo=False)
    assert cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": vei["id"]}).status_code == 400
    assert cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": 999999}).status_code == 400


def test_trazer_dos_documentos(cli):
    _limpar_cadastros(cli)
    _viagem_mdfe(cli)
    r = cli.post("/api/cadastros/trazer-dos-documentos").json()
    assert r == {"motoristas": 1, "veiculos": 2}
    placas = {v["placa"]: v["tipo"] for v in cli.get("/api/veiculos").json()}
    assert placas == {"ABC1D23": "tracao", "REB0X00": "reboque"}
    assert [(m["nome"], m["cpf"]) for m in cli.get("/api/motoristas").json()] == [MOTORISTAS[0]]
    assert cli.post("/api/cadastros/trazer-dos-documentos").json() == {"motoristas": 0, "veiculos": 0}


def test_limpar_base_mantem_cadastro_e_apaga_atribuicoes(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    vei = _veiculo(cli)
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": vei["id"]})
    cli.delete("/api/dados")
    assert [v["placa"] for v in cli.get("/api/veiculos").json()] == ["XYZ9A87"]
    assert cli.get("/api/veiculos").json()[0]["viagens"] == 0


def test_cadastro_e_de_cada_usuario(usuario_teste):
    ana, _ = _cliente("ana@trecho.local")
    beto, _ = _cliente("beto@trecho.local")
    _limpar_cadastros(ana)
    _limpar_cadastros(beto)
    _veiculo(ana)
    _motorista(ana)
    assert beto.get("/api/veiculos").json() == [] and beto.get("/api/motoristas").json() == []
    assert len(ana.get("/api/veiculos").json()) == 1


def test_conjunto_com_uma_tracao_e_varios_reboques(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    cavalo = _veiculo(cli, placa="CAV1A11")
    reb1, reb2 = _veiculo(cli, placa="CAR1B22", tipo="reboque"), _veiculo(cli, placa="CAR2C33", tipo="reboque")
    r = cli.put(f"/api/viagens/{ref}/atribuicao", json={"veiculo_id": cavalo["id"], "reboque_ids": [reb2["id"], reb1["id"]]})
    assert r.status_code == 200, r.text
    assert [x["placa"] for x in r.json()["reboques"]] == ["CAR2C33", "CAR1B22"]  # mantém a ordem escolhida

    v = cli.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["reboques"], v["reboques_xml"]) == ("CAV1A11", ["CAR2C33", "CAR1B22"], ["REB0X00"])
    assert {c["placa"] for c in v["lista_ctes"]} == {"CAV1A11"}  # as análises seguem pela placa de tração
    usos = {x["placa"]: x["viagens"] for x in cli.get("/api/veiculos").json()}
    assert usos == {"CAV1A11": 1, "CAR1B22": 1, "CAR2C33": 1}
    assert cli.delete(f"/api/veiculos/{reb1['id']}").status_code == 409  # reboque em uso também não sai
    troca = {"placa": "CAR1B22", "tipo": "tracao"}
    assert cli.put(f"/api/veiculos/{reb1['id']}", json=troca).status_code == 409  # nem troca de tipo

    # só os reboques: a tração volta a ser a do MDF-e
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"reboque_ids": [reb1["id"]]})
    v = cli.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["reboques"], v["atribuicao_manual"]) == ("ABC1D23", ["CAR1B22"], True)

    cli.delete(f"/api/viagens/{ref}/atribuicao")
    assert cli.get(f"/api/viagens/{ref}").json()["reboques"] == ["REB0X00"]


def test_regras_do_conjunto(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    cavalo = _veiculo(cli, placa="CAV1A11")
    reb = _veiculo(cli, placa="CAR1B22", tipo="reboque")
    put = lambda corpo: cli.put(f"/api/viagens/{ref}/atribuicao", json=corpo).status_code
    assert put({"veiculo_id": reb["id"]}) == 400                       # reboque não entra como tração
    assert put({"reboque_ids": [cavalo["id"]]}) == 400                 # tração não entra como reboque
    assert put({"reboque_ids": [reb["id"], reb["id"]]}) == 400         # repetido
    extras = [_veiculo(cli, placa=f"CAR{i}D{i}{i}", tipo="reboque")["id"] for i in range(4)]
    assert put({"reboque_ids": [reb["id"], *extras]}) == 400           # mais de 4 reboques
    assert put({"reboque_ids": extras}) == 200


def test_reboques_em_romaneio(cli):
    _limpar_cadastros(cli)
    rom = {"Romaneio": "5151"}
    _enviar(cli, {"1.xml": _cte_obs(1, obs_cont=rom, valor="100.00")[1]})
    reb = _veiculo(cli, placa="CAR1B22", tipo="reboque")
    assert cli.put("/api/viagens/R5151/atribuicao", json={"reboque_ids": [reb["id"]]}).status_code == 200
    v = cli.get("/api/viagens/R5151").json()
    assert (v["reboques"], v["atribuicao_manual"]) == (["CAR1B22"], True)
    assert next(i for i in cli.get("/api/viagens").json()["itens"] if i["ref"] == "R5151")["reboques"] == ["CAR1B22"]


def _usos(cli):
    mots = {m["nome"]: (m["viagens"], m["viagens_manuais"]) for m in cli.get("/api/motoristas").json()}
    return mots, {v["placa"]: (v["viagens"], v["viagens_manuais"]) for v in cli.get("/api/veiculos").json()}


def test_viagens_dos_documentos_contam_no_cadastro(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    cli.post("/api/cadastros/trazer-dos-documentos")
    do_xml = MOTORISTAS[0][0]
    assert _usos(cli) == ({do_xml: (1, 0)}, {"ABC1D23": (1, 0), "REB0X00": (1, 0)})

    # atribuir à mão o mesmo motorista não conta a viagem duas vezes
    mesmo = cli.get("/api/motoristas").json()[0]
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"motorista_id": mesmo["id"]})
    assert _usos(cli)[0] == {do_xml: (1, 1)}

    # trocar à mão: a viagem passa para quem foi atribuído; o reboque do MDF-e continua
    mot, vei = _motorista(cli), _veiculo(cli)
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"motorista_id": mot["id"], "veiculo_id": vei["id"]})
    assert _usos(cli) == ({do_xml: (0, 0), "CARLOS DE TESTE": (1, 1)},
                          {"ABC1D23": (0, 0), "REB0X00": (1, 0), "XYZ9A87": (1, 1)})

    # quem só aparece nos documentos pode sair do cadastro
    reb = next(v for v in cli.get("/api/veiculos").json() if v["placa"] == "REB0X00")
    assert cli.delete(f"/api/veiculos/{reb['id']}").status_code == 200


def test_viagens_de_romaneio_contam_no_cadastro(cli):
    _limpar_cadastros(cli)
    obs = {"Romaneio": "6161", "Placa": "ABC1D23", "Motorista": "ZE DO ROMANEIO"}
    _enviar(cli, {f"{n}.xml": _cte_obs(n, obs_cont=obs)[1] for n in (1, 2)})
    _motorista(cli, nome="Zé do Romaneio", cpf=None)
    _veiculo(cli, placa="ABC1D23")
    reb = _veiculo(cli, placa="CAR1B22", tipo="reboque")
    assert _usos(cli) == ({"Zé do Romaneio": (1, 0)}, {"ABC1D23": (1, 0), "CAR1B22": (0, 0)})
    cli.put("/api/viagens/R6161/atribuicao", json={"reboque_ids": [reb["id"]]})
    assert _usos(cli)[1] == {"ABC1D23": (1, 0), "CAR1B22": (1, 1)}


def _conferir_links(cli):
    """O filtro aberto ao clicar no cadastro mostra exatamente as viagens contadas nele."""
    total = lambda **f: cli.get("/api/viagens", params=f).json()["total"]
    for m in cli.get("/api/motoristas").json():
        assert total(motorista=m["chave"]) == m["viagens"], m
    for v in cli.get("/api/veiculos").json():
        assert total(placa=v["placa"]) == v["viagens"], v


def test_filtro_do_cadastro_acha_as_viagens(cli):
    _limpar_cadastros(cli)
    ref = _viagem_mdfe(cli)
    _enviar(cli, {"r.xml": _cte_obs(7, obs_cont={"Romaneio": "7171", "Placa": "ABC1D23", "Motorista": "ZE DO ROMANEIO"})[1]})
    cli.post("/api/cadastros/trazer-dos-documentos")
    _conferir_links(cli)
    assert cli.get("/api/viagens", params={"placa": "REB0X00"}).json()["total"] == 1  # reboque também filtra

    # à mão: motorista sem CPF e com acento, e reboque num romaneio
    mot = _motorista(cli, nome="José Antônio", cpf=None)
    reb = _veiculo(cli, placa="CAR1B22", tipo="reboque")
    cli.put(f"/api/viagens/{ref}/atribuicao", json={"motorista_id": mot["id"]})
    cli.put("/api/viagens/R7171/atribuicao", json={"reboque_ids": [reb["id"]]})
    assert _usos(cli)[0]["José Antônio"] == (1, 1) and _usos(cli)[1]["CAR1B22"] == (1, 1)
    _conferir_links(cli)


def test_filtro_de_motorista_cadastrado_sem_cpf(cli):
    _limpar_cadastros(cli)
    _viagem_mdfe(cli)
    m = _motorista(cli, nome=MOTORISTAS[0][0], cpf=None)  # o documento traz o CPF, o cadastro não
    assert (m["viagens"], m["chave"]) == (1, MOTORISTAS[0][1])
    _conferir_links(cli)
