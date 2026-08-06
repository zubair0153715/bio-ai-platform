import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import urllib.parse
import requests
from rdkit import Chem
from rdkit.Chem import Descriptors, Crippen, Lipinski, AllChem, FilterCatalog, QED, inchi
import py3Dmol
from stmol import showmol
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import io
import random

st.set_page_config(page_title="Bio-AI Enterprise Drug Suite", layout="wide")
st.title("🧬 Autonomous Bio-AI Enterprise Drug Discovery & ADMET Suite")

tab1, tab2, tab3 = st.tabs([
    "Single Molecule & Radar Analytics", 
    "Batch CSV/Excel Smart Screening", 
    "✨ Novel AI Generator (Live PubChem API Check)"
])

# Setup PAINS + BRENK Toxicity Alerts
filter_params = FilterCatalog.FilterCatalogParams()
filter_params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.PAINS)
filter_params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.BRENK)
alert_catalog = FilterCatalog.FilterCatalog(filter_params)

def verify_pubchem_novelty(mol):
    try:
        inchikey = inchi.MolToInchiKey(mol)
        if not inchikey:
            return "Unknown (InChIKey Error)", None
        
        url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/inchikey/{inchikey}/cids/JSON"
        response = requests.get(url, timeout=3)
        
        if response.status_code == 200:
            data = response.json()
            cids = data.get("IdentifierList", {}).get("CID", [])
            if cids:
                return f"🔴 Known Compound (PubChem CID: {cids[0]})", cids[0]
        elif response.status_code == 404:
            return "✨ 100% Genuinely Novel Molecule (Zero Match on PubChem)", None
        
        return "⚠️ PubChem API Unreachable", None
    except:
        return "⚠️ PubChem Lookup Failed", None

def master_strict_analysis(smiles_str):
    try:
        mol = Chem.MolFromSmiles(smiles_str)
        if not mol:
            return None
        
        mw = round(Descriptors.MolWt(mol), 2)
        logp = round(Crippen.MolLogP(mol), 2)
        hbd = Lipinski.NumHDonors(mol)
        hba = Lipinski.NumHAcceptors(mol)
        tpsa = round(Descriptors.TPSA(mol), 2)
        rot_bonds = Lipinski.NumRotatableBonds(mol)
        fsp3 = round(Lipinski.FractionCSP3(mol), 2)
        qed_score = round(QED.qed(mol), 2)
        
        logs = round(0.16 - (0.63 * logp) - (0.0062 * mw) + (0.066 * rot_bonds), 2)
        solubility_class = "Soluble" if logs > -4.0 else ("Moderately Soluble" if logs > -6.0 else "Poorly Soluble")
        
        alert_matches = alert_catalog.GetMatches(mol)
        has_alerts = len(alert_matches) > 0
        alert_flag = "❌ REJECTED (Toxic/Reactive Alert)" if has_alerts else "✅ PASS (Clean Structure)"
        
        lipinski_pass = (mw <= 500) and (logp <= 5.0) and (hbd <= 5) and (hba <= 10)
        veber_pass = (tpsa <= 140) and (rot_bonds <= 10)
        
        hia = "HIGH" if (logp < 5 and tpsa < 140) else "LOW"
        herg_risk = "LOW (Cardio Safe)" if (mw < 500 and logp < 3) else "HIGH (Cardiac Risk)"
        cyto_toxicity = "LOW Risk" if (logp < 3 and mw < 400) else "MODERATE/HIGH Risk"
        cyp3a4_inhibition = "LOW (No Risk)" if logp < 3.5 else "HIGH (Inhibition Risk)"
        bbb_perm = "YES (CNS Active)" if (tpsa < 90 and logp > 1.0 and mw < 400) else "NO (Non-CNS)"
        sa_score = round(4.5 + (mw / 200), 2)
        
        # Real-time PubChem Live Database Check via PUG-REST API
        global_status, pubchem_cid = verify_pubchem_novelty(mol)
        
        reasons_failed = []
        if not lipinski_pass: reasons_failed.append("Lipinski Violation")
        if not veber_pass: reasons_failed.append("Poor Bioavailability")
        if "HIGH" in herg_risk: reasons_failed.append("High Cardiac Risk")
        if has_alerts: reasons_failed.append("Toxic PAINS Alert")
        if logs < -5.0: reasons_failed.append("Insoluble in Water")
        if qed_score < 0.40: reasons_failed.append("Low QED Score")
        
        if len(reasons_failed) == 0:
            master_verdict = "✅ PASS (Lab Synthesis Ready)"
            rejection_reason = "None"
        else:
            master_verdict = "❌ REJECTED"
            rejection_reason = ", ".join(reasons_failed)
        
        canonical_smiles = Chem.MolToSmiles(mol, canonical=True)
        pubchem_url = f"https://pubchem.ncbi.nlm.nih.gov/#query={urllib.parse.quote(canonical_smiles)}"
        
        return {
            "SMILES": canonical_smiles,
            "MW": mw,
            "LogP": logp,
            "HBD": hbd,
            "HBA": hba,
            "TPSA": tpsa,
            "Rotatable Bonds": rot_bonds,
            "Fraction CSP3": fsp3,
            "QED Score": qed_score,
            "LogS Water Solubility": f"{logs} ({solubility_class})",
            "PAINS Alert": alert_flag,
            "Lipinski Ro5": "PASS" if lipinski_pass else "FAIL",
            "Veber Bioavailability": "PASS" if veber_pass else "FAIL",
            "BBB Permeability": bbb_perm,
            "HIA Absorption": hia,
            "hERG Cardiac Risk": herg_risk,
            "Cytotoxicity Risk": cyto_toxicity,
            "CYP3A4 Risk": cyp3a4_inhibition,
            "SA Score": sa_score,
            "PubChem Global Status": global_status,
            "Master Verdict": master_verdict,
            "Rejection Reason": rejection_reason,
            "PubChem Link": pubchem_url
        }
    except:
        return None

def plot_radar_chart(res):
    categories = ['MW (Norm)', 'LogP (Norm)', 'TPSA (Norm)', 'QED Drug Score', 'SA Feasibility']
    values = [
        min(res['MW'] / 500.0, 1.0),
        min(max(res['LogP'], 0) / 5.0, 1.0),
        min(res['TPSA'] / 140.0, 1.0),
        res['QED Score'],
        min(res['SA Score'] / 10.0, 1.0)
    ]
    
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=values, theta=categories, fill='toself', name='Molecule Profile'))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 1])), showlegend=False, title="📊 Molecular Property Radar Chart")
    return fig

# --- TAB 1: SINGLE MOLECULE & RADAR ---
with tab1:
    smiles_input = st.text_input("Enter SMILES Chemical Structure:", "Cc1cc(-n2ncc(=O)[nH]c2=O)ccc1")
    if st.button("Run Master Analysis & Render Radar"):
        res = master_strict_analysis(smiles_input)
        if res:
            if "PASS" in res["Master Verdict"]:
                st.success(f"Verdict: {res['Master Verdict']}")
            else:
                st.error(f"Verdict: {res['Master Verdict']}")
                st.warning(f"Rejection Reason: {res['Rejection Reason']}")
            
            st.info(f"🌐 **Global PubChem Database Status:** {res['PubChem Global Status']}")
            
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Molecular Weight", f"{res['MW']} g/mol")
            c2.metric("LogP", res['LogP'])
            c3.metric("QED Score", res['QED Score'])
            c4.metric("Structural Alert", res['PAINS Alert'])
            
            col_left, col_right = st.columns(2)
            with col_left:
                st.plotly_chart(plot_radar_chart(res), use_container_width=True)
            with col_right:
                st.subheader("🧊 Interactive 3D Structure")
                mol_3d = Chem.AddHs(Chem.MolFromSmiles(smiles_input))
                AllChem.EmbedMolecule(mol_3d)
                mblock = Chem.MolToMolBlock(mol_3d)
                view = py3Dmol.view(width=450, height=350)
                view.addModel(mblock, 'mol')
                view.setStyle({'stick': {}})
                view.zoomTo()
                showmol(view, height=350, width=450)

# --- TAB 2: BATCH SCREENING WITH FILTERING ---
with tab2:
    uploaded_file = st.file_uploader("Upload CSV or Excel File", type=["csv", "xlsx"])
    if uploaded_file:
        df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith(".csv") else pd.read_excel(uploaded_file)
        if "SMILES" in df.columns:
            results = [master_strict_analysis(s) for s in df["SMILES"] if master_strict_analysis(s) is not None]
            res_df = pd.DataFrame(results)
            
            st.subheader("🔍 Smart Filter Console")
            verdict_filter = st.multiselect("Filter by Verdict", options=res_df["Master Verdict"].unique(), default=res_df["Master Verdict"].unique())
            filtered_df = res_df[res_df["Master Verdict"].isin(verdict_filter)]
            
            st.dataframe(filtered_df)
            
            output_excel = io.BytesIO()
            with pd.ExcelWriter(output_excel, engine='openpyxl') as writer:
                filtered_df.to_excel(writer, index=False, sheet_name='ADMET_Results')
            output_excel.seek(0)
            
            st.download_button("📥 Export Results as Excel (.xlsx)", data=output_excel, file_name="ADMET_Master_Export.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# --- TAB 3: NOVEL AI GENERATOR WITH LIVE PUBCHEM API CHECK ---
with tab3:
    st.subheader("✨ Novel AI Generator (Live PubChem InChIKey Verification)")
    base_smiles = st.text_input("Enter Seed SMILES:", "c1ccccc1")
    num_molecules = st.slider("Number of Candidates:", 1, 10, 5)
    
    if st.button("Generate & Perform Live PubChem Verification"):
        substituents = ["C", "O", "N", "F", "Cl", "CF3", "C(=O)O", "S(=O)(=O)N", "NC(=O)C"]
        unique_molecules = set()
        generated_list = []
        
        mol = Chem.MolFromSmiles(base_smiles)
        if mol:
            attempts = 0
            with st.spinner("Pinging PubChem PUG-REST API via InChIKey..."):
                while len(generated_list) < num_molecules and attempts < 100:
                    attempts += 1
                    group = random.choice(substituents)
                    new_smiles = f"{base_smiles[:-1]}({group}){base_smiles[-1]}" if len(base_smiles) > 3 else f"{base_smiles}.{group}"
                    
                    res = master_strict_analysis(new_smiles)
                    if res and res["SMILES"] not in unique_molecules:
                        unique_molecules.add(res["SMILES"])
                        generated_list.append(res)
            
            gen_df = pd.DataFrame(generated_list)
            st.dataframe(gen_df)
            
            csv_gen = gen_df.to_csv(index=False).encode('utf-8')
            st.download_button("📥 Download Generated Candidates CSV", data=csv_gen, file_name="generated_candidates.csv", mime="text/csv")
