# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/icons.py -- The toolbar's icons (KIUT's own), 22 x 22 PNG images as text
"""
import base64

_PNG = {
    'open': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAACmUlEQVR4nNVUzYoTQRD+qmac9P7NDmwQFGWTHAbZHPMEQfAFPItv'
        'IXqaqw+hL7DgyQeYk+JB1OPuMux6EA8ya8jMMJtstvvzYBKjxjUKHvygKOiu+uqnuwr4b0FSSOqvZH9/3/tnwZMk0VVtJU1Tv9/v'
        'X2RZdj+KovuDwcCKyDw7km5jY0Orqnodx/EDkh4At5RMBAAIAP7W1pYAgHMuXl9f71dVBd/3v3Ow1iKKov7BwcGhiDxdJeMZg4iI'
        '32g00Gg0fiImCVVFq9V6kmWZBfBCVdU556b33N7eljzPP+/t7X0mCf/4+NgBoLX2+XA4LKqqcgCW9ZJlWQrJawDuWGsXAzsR0SAI'
        'XgE4nfunaWpINlYpcVbhghaSM72WpqmZGxwdHT1sNpuPTk9PCWCVAFxyNt7Z2ZE8zx/HcfzYBwBVPSQZAnAiUv9B5t8ikSFJVdVD'
        'YPp4IpIHQQAAqYjc9X1fLy4uln6pHzGzJfksCILbIpIvEn8qiuJcVWNVHe/u7o7+JNuTkxMDIC6K4lxEPs2Jx+Pxx8lk4kSkGYbh'
        'FZJjfO3/sl4uQgAwz/Mrg8GgWVWVc859BABNkkSNMRPP896HYahlWV4XEU4r4WUysynL8noYhup53ntjzCRJEtVutyvtdntE8sPm'
        '5maD5NWFbH6HrzNMXp36fmi326NutyuLgzBUVYhIi6QC8C7bdos2ItJSVQAYzsi00+nMyN8YY2CtvSkiTkTOp/oyORcRZ629aYwB'
        'gDcA0Ol0dHEpyHA4dADuZVnWFxEheenjzWxI3pj6ztvn93o9BwDOubeqqlEU3TLG3Fqhv3OMRiOoKpxzbwGg1+s5H9PdWtf1y7qu'
        '+2dnZ64oit99s58yX1tb07qu302PVhquv8IXa/RzsvSyIBYAAAAASUVORK5CYII='
    ),
    'export_png': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAACSUlEQVR4nMVUwUobURQ9581EmOi4MJCFi3ZTBBcWbEvpohUK/QW3'
        'brvoxj+YbgVx5R906R90IXSnJaUuUqLxTRChUB1sMpOahKd5twsnaYxpHJHSA7M5c+555917eUBGiIhTKpVyIsKsNf8HvYSHh4cr'
        'zWbzfa1We5jyalzd2J8pCAAk301NTQXW2keD/H2Me6gnSXJJ0mQRjzVOr9tL5pB0STJtz9had4wpSdphnqQiKQAuUo1kTiwiiqTs'
        '7e0thmH4QESYcrDWto6Pj2cqlcqzq/Cjh3iDTIVydHT0pFgs7lhrP6SpLABYay87nc5GsVj8HIbhy6uSm+ajWiEA0G63f5L8Pjs7'
        'u3RwcLAG4KLZbEJE1gqFwps4jnfOz8+/DdZca9mYVthKpfJ0enr6o7V2ptPp/FJK5T3PU8aYH8aYx3Nzc1FPe2srAICkFRF3fn7+'
        'S71ef+u6Lkh6ALoiglartZKaOqNMb0WpVMoBwP7+/mqj0ZBGoyHVanU1vdVfN+paSBFRo4YgIg4AaK03tdabg9yQTg3t/T9EGIYL'
        'SZJsa63XB55HZ/Arl8sT5XJ5YpjvabXW60mSbIdhuACk66aUKvi+//r09NQl2QXQHXH+KK7Pa62f+77/6uzsrNA3NsbYOI4NgFyt'
        'VlvqdrvKcZxM0+5prbW5OI6NMcb2jQGA5ITv+y88z/uUrYHX0W63Qf6ZmxsEgSK5G0XRRj6fXzw5ObnE3Z5TALCTk5NuFEVfSe4G'
        'QXDX+uzoZxcRZ2tr615my8vLSIeP3zcEYS200zcLAAAAAElFTkSuQmCC'
    ),
    'export_svg': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAACW0lEQVR4nMWUPWiTURSGn3OTr6Y/iknBwUGhOCkK/qAOWhCc6uRQ'
        'x45VKU0jDv4st1mELoJUEWe3dtDGCOJSBAUVfwbR0U0RxBatTW2+ft/rkLTEJk1jQXymyzn3vBzec+6FFumfUGLwlQIka7Xm/6Bq'
        'hyMPNHDlmUYvFrUTwHu5ZnVNkwCjYAAyhtq34sOYXQAf9tDUknWFa5gtfWfJGeVWLjcV9pLbw0pnCYOkDJNk6Z7mtcm1EpLMzOL6'
        'BM7MBIRIRuXcWsfey5mZzk1qf7agHUhWEYQIShceKTN0X4cw01pDrAt6yeVHUa6gA51pnsu4i5kwYoCkWFoqc70zw8tsQcfyo8ir'
        'XrzOijxIQC5iJgr5tGUbvcMFjQHh4jxEMNa+lZOLczwPHe8FGNTZ0XBlvOTyZvH5ezrY0cXjWGSiRX7i6AhSuKjMl0jsG++zr3g5'
        '8vWzaOhP3iz200rePm2vF+Y5m0gAjnZERAxhmYHxPvvaP6FEI9F1GbyjAGB4SrnLT6XLT6XhKeUA/LTW3KgaZF5yjSbcP6EEQLao'
        'm9mibtbGavFerjLEf/xJGcDQQ+3dnObGwgxvPpe4lO7BzX7kD+92QwLgA0S18eW72zsYa89wYG6WkVun7F3Fp5juVBcnSjMkJ89Y'
        'xKriKo1iK/FsUYdTXRyf+0Y3VPdYEfHCD8qIYKSoXoRbfhDrUr0rESz8oKyo+pAAAsCMtrZOjgYpnrQkuIrwF5hVtADMe7mZIwQW'
        'cy3YxP7yL5awv/pOQcRtKZLhIm/luJp5QbiR5lpiZeca7eZGqA6f32hdCrRyH7QDAAAAAElFTkSuQmCC'
    ),
    'export_pdf': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAIAAABL1vtsAAAAW0lEQVR4nGNgoCKwwQuob0RUVBRFRkSBAflGRMEAmUZEIQFyjIhC'
        'BSQbgcdro0bQyIgtcnIkIZxG/EcCyFw0WdKMgIvDZQm7Atm1mK4g7BGKwmJwRCoVjCAbAAC4Qxl9gDkMRgAAAABJRU5ErkJggg=='
    ),
    'fit_sheet': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAADNUlEQVR4nK1VTWsjRxCt192j0Ugef0SIGGPZBMTiJeCLwgb2kNUx'
        'yY8Iy0Kuue5R1jXHXANLCLn5vnu0ySGQIF0MZo1kHGQL42D8oRmN50MzXTlYMysHzZINKSim6ap+XVP9+jXRjLVaLcHMcsZBOcbM'
        '6HQ6RurMLHITc+bV3t6eYmY1O87JzcBVCgqADw4OPq7Vap/e3NwklmXJ1dXVfQDxPJDT09OPDMP4zvO8uFKpqPPz8zcAfmdmAUAj'
        '3WUwGGwKIX5ZWFh46roumaZJruv+RETHAAQzayKidAzgUaVS+SYIArJtmxzH+cPzvJf1ev3X3d1dqPtcJP1+/1GlUnl6eXk5KZVK'
        'hhCCarXac8Mw5rZuMpnQ7e0tRVFEw+HQr9VqT8bj8dcA9judjjHbq9DzvMSyLBWG4X4YhvuO4zAzJ/OAAcjpbz8rlUpfeJ6XEJH7'
        'oMdEREIIQyklpZQURdGber3+/dxS/2G9Xu+laZpNpRQRkZXhEZFmZqmU6vi+/2pxcZGIqDhlQfqd50VmVkIIc2lpiVzXfaW1/pGZ'
        'ZaPRiAUAJiJsbm7eJEnytlAoEDMnUzbEAOZ6GmPmpFAoUBAEb7e2tv6cntk73jEzmNli5n/TgQfGzCSltFqtVoaXDQAwAP3BqO/A'
        'dbvdztbPv4b/g2XArVZLAPjPGzGzmJWFDKjdbuskSXwgV3dyDQAB8KdEuAee7sJHR0efFIvFx1EUpeRXRJRHtSwGQEZRRFLKx4PB'
        'YOW+eIbodrsKQCKE+Na27Rej0Yi01uGUVkEe3dIYEQWO45BlWS/iOP4MQEJEYvZK+3EcJ2EYQgjxZb/ftwDo911pIgIRNYMgYABa'
        'az1J47PAdrlcltfX175lWU3TNJvLy8v0PhFyHIfCMKS7u7tJtVo1giAwM+CTkxPNzOL4+Pj1aDR6tr6+/iSVzeFw+DMz9+bJJhHV'
        'bdt+rrWmarVqjMfj3wzD6E1l+J4eqTgfHh5+vra29tXV1VVcLpfVZDL5YWNj43pexcwsLi4umr7vJysrK/Ls7Oxwe3v7r/TReJCY'
        'A/AhT1PG1SxhelCi2+3KdK7RaKSCkweSFbOzs/NAEv4GkLkVTJrHJfoAAAAASUVORK5CYII='
    ),
    'crosshair': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAABq0lEQVR4nM2UsY7TQBCG/xl7I0VJLEiTR0h5QrRIoeAxKKiuoeUx'
        'aKG+Oi9xoqUCpBQp4ihdau+uI7Hx/hR4c+FIInMCHb80zeifTzOzYwOPJZICAGVZXllrX67X6yfH+XPSDmxpQR8Gg8EtgGddaruA'
        '0YK9tTbGGPdd/J3BAFREVEQuruAh4D/S44LbCyAAiEinGk2FJPV+zOfz7CdLqKqGJFTVkZTFYpGdqklnmLddMHV0SqvV6qMx5oVz'
        'DiGEaxG5BvD9UscCAMvl8qooivfOOaZXT+OLiMnzfNY0DUgiyzI0TfOJZEjTtH4Oh0OpqurddDr9mjqeTCaTV/1+H6q/rpAknHPY'
        '7/cgCWMMxuPx7P7VxRhRFAWstZPDKrz3n7fb7cxaC2PM3TgiGkKgqr7u9XpvVDXf7XY3dV3fiIhmWdYkbwgBdV3De//t0op+U1mW'
        't1VVcbPZPO/iP76K7EwYkhJjDO3IozbfO+OXA1hEKCLNqQDQtA+UHjUe5U8FD+B/of8CHElGkmc/pAeBRWQwGo1UVfMu/i6m9PN5'
        '671/CuBLm49dm/qr+gHkBR81OLzdQwAAAABJRU5ErkJggg=='
    ),
    'launch_gui': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAAAdElEQVR4nO2TSwrAIAxEZ4r3v3K6ioiYmg8uhL6lmOckROA2mCkS'
        'ETGFJAHgySbaPZpKbMkUkiwntsZSEo9SnW1Z/CUFgGZd9rKSAge2QmmrQyvFrqOxzp14N9MZt1hlHmlIHJGGxRF+cWe5x5kfOHMs'
        '8X28jaEoLQaeZfkAAAAASUVORK5CYII='
    ),
    'origin': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAAAdklEQVR4nO3UwQ6AMAgDUPD//xkvcxksLGztabE3o3mGSRW5ImZm'
        'qPFkKIo7OGII3uEMOcU7rKo63hivGWcu1oKi08eLiZPQ4NP8MA/OtgaCV/VP4cr+rkoE/ysy3C0/pbrtZfSt+CaY6urGKdR59/mt'
        'sI6wlBc7hFvnMwtOtAAAAABJRU5ErkJggg=='
    ),
    'theme_dark': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAAAcElEQVR4nO2USQ7AIAwDSf//Z3OJVCSyOBFVL/hsDyYsY1x9LWFM'
        'ALB6RfJY6FCg64sWeLpQ9dTAiBIk3G2sos6AAlfaLpkcfEq/gctjccHC3P49k4MNtVqbYKO1C/c2yD5pMxNNrfIJvaHGOVyd1wT4'
        'UigR9j0DtgAAAABJRU5ErkJggg=='
    ),
    'theme_light': (
        'iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAAAoklEQVR4nMWU2w7AIAhD6eL//zJ7mcYRwOJM1lfsoeJF5E/po4rn'
        'soBTYQa4Q3fgnmeAASBbuIJaD6KFttkqqV3rGlVVKzvwAqSJdqEiIo2FVs/gigrp/IgmzSvOxmirAJAlT0dRkW3SslRfFAJX93lV'
        'Dw8vgjBQkeSBMA37AVKJbRrmVnhBXqbKP1H2ZGOIPnydxIShwV4g6lYwsmM4Bra6AR/co+OlDlMmAAAAAElFTkSuQmCC'
    ),
}


def icon_bytes(name):
    return base64.b64decode(_PNG[name])
