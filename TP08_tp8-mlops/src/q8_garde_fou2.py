# Question 8 : la fuite renommee montant_verifie, nom anodin qu'un collegue ajouterait a la liste blanche.
# Avec la liste du TP, le garde-fou 1 la refuse encore ; une fois le nom "autorise", seul le garde-fou 2 reste.
import sys
import flow_xai
if len(sys.argv) > 1 and sys.argv[1] == 'liste-elargie':
    flow_xai.AUTORISEES.add('montant_verifie')
    print('liste blanche elargie :', sorted(flow_xai.AUTORISEES))
flow_xai.controle('models/model_fuite_renommee.pkl', 'data/transactions_fuite_renommee.csv')
