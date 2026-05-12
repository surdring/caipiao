export interface QimenData {
  qimen: {
    solar_term: string;
    dun_type: string;
    ju_number: number;
    yuan: string;
    date: string;
    time: string;
    xun_shou: string;
    earth_plate: Record<string, string>;
    star_plate: Record<string, string>;
    door_plate: Record<string, string>;
    god_plate: Record<string, string>;
  };
  strategies: Strategy[];
  stats: {
    chiSquareP: number;
    pAdjusted: number;
    cramersV: number;
  };
  disclaimer: string;
  processLog?: { step: number; label: string; desc: string; elapsed_ms: number }[];
}

export interface NumberDetailDimension {
  name: string;
  /** 维度数值：整数频次或浮点权重/得分 */
  value: number;
  desc: string;
}

export interface NumberDetail {
  number: string;
  score: number;
  dimensions: NumberDetailDimension[];
  source: string;
}

export interface NumberDetails {
  red: NumberDetail[];
  blue: NumberDetail[];
}

export interface Strategy {
  group: number;
  strategyName: string;
  strategy: string;
  red: string[];
  blue: string[];
  confidence: "high" | "medium" | "low";
  reason: string;
  explanation: string;
  numberDetails: NumberDetails;
}

export interface SavedPrediction {
  id: number;
  date: string;
  lotteryType: string;
  qimen: QimenData['qimen'];
  strategies: Strategy[];
  stats: QimenData['stats'];
  savedAt: string;
}
