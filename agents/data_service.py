from pathlib import Path
import pandas as pd 

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = (
    PROJECT_ROOT 
    / "data" 
    /"raw" 
    /"Data_Nalanda_Projects.xlsx"
)

def load_projects():
    df = pd.read_excel(
        DATA_FILE,
        sheet_name=0,
        header=2
    )

    df.columns = [
        str(column).strip()
        for column in df.columns
    ]

    return df

def get_all_ulbs():
    df = load_projects()

    ulb_column = "ULB with Seating capacity"

    ulbs = (
        df[ulb_column]
        .dropna()
        .astype(str)
        .str.strip()
        .unique()
        .tolist()
    )

    return ulbs